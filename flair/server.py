"""Le front de Flair, à la direction artistique de Treats : une page, quatre vues, le dock en menu.

    uv run python -m flair.server        puis ouvrir http://localhost:8600

Le serveur assemble la page (police, logo, dessins et icônes embarqués) et expose les agents au
navigateur. Une exécution tourne dans un fil à part ; la page lit ses étapes au fur et à mesure.
"""

from __future__ import annotations

import base64
import json
import re
import threading
import uuid
from pathlib import Path

import uvicorn
from langfuse import get_client
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from flair import approval, clinics
from flair.agents import SPECIES, Run, orchestrate
from flair.run import QUESTION, QUESTIONS
from flair.store import Db

WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = WEB / "assets"
SERIES = "bilans_seniors_chat"
PORT = 8600

_lock = threading.Lock()            # un seul client ClickHouse pour les lectures de la page
_api_db: Db | None = None
_models: dict = {}
_models_lock = threading.Lock()
_runs: dict[str, dict] = {}
_normal: dict | None = None


def api_db() -> Db:
    global _api_db
    if _api_db is None:
        _api_db = Db()
    return _api_db


def models() -> tuple:
    """Timestral et Mistral, chargés une seule fois."""
    with _models_lock:
        if not _models:
            from flair.forecast import Forecaster
            from flair.llm import MistralLLM

            _models["forecaster"] = Forecaster()
            _models["llm"] = MistralLLM()
        return _models["forecaster"], _models["llm"]


def series_of(species: str) -> str:
    return SPECIES[species]["series"]


def normal_capacity(clinic: str, species: str = "chat") -> float:
    global _normal
    if _normal is None:
        _normal = {(c, s): slots for c, s, slots in clinics.capacity(clinics.simulate())}
    return _normal[(clinic, series_of(species))]


def reply(data, status: int = 200) -> Response:
    return Response(json.dumps(data, ensure_ascii=False, default=str), status_code=status,
                    media_type="application/json; charset=utf-8")


# ───────────────────────────── la page

def _image(name: str) -> str:
    """Un dessin de la marque, en clair et en sombre : deux images, l'une masquée selon le thème."""
    out = []
    for suffix, cls in ((".webp", "clair"), (".sombre.webp", "sombre")):
        data = base64.b64encode((ASSETS / "img" / f"{name}{suffix}").read_bytes()).decode()
        out.append(f'<img class="dessin {cls}" alt="" src="data:image/webp;base64,{data}">')
    return "".join(out)


def build_page() -> str:
    html = (WEB / "index.html").read_text()
    icons = json.loads((ASSETS / "icons.json").read_text())
    font = ASSETS / "fonts" / "satoshi-variable.woff2"
    font_face = ""
    if font.exists():                                   # la police n'est pas commitée : sans elle, police système
        data = base64.b64encode(font.read_bytes()).decode()
        font_face = ('@font-face{font-family:"Satoshi Variable";font-weight:300 900;font-display:swap;'
                     f'src:url(data:font/woff2;base64,{data}) format("woff2")}}')
    logo = (ASSETS / "img" / "treats.svg").read_text()
    logo = re.sub(r'fill="(?!none)[^"]*"', 'fill="currentColor"', logo)
    logo = re.sub(r'<svg ', '<svg class="logo" role="img" aria-label="Treats" ', logo, count=1)
    html = html.replace("{{FONT}}", font_face).replace("{{LOGO}}", logo).replace("{{QUESTION}}", QUESTION)
    html = re.sub(r"\{\{IC:(\w+)\}\}", lambda m: (
        '<svg class="ic" viewBox="0 0 24 24" fill="none" aria-hidden="true">'
        + icons[m.group(1)].replace('stroke-width="1.5"', 'stroke-width="1.6"') + "</svg>"), html)
    html = re.sub(r"\{\{IMG:([\w-]+)\}\}", lambda m: _image(m.group(1)), html)
    if "{{" in html:
        raise SystemExit("Page refusée : il reste un repère non remplacé : " + html[html.index("{{"):][:40])
    if "—" in html or "–" in html:
        raise SystemExit("Page refusée : il reste un tiret long.")
    return html


async def page(request: Request) -> Response:
    return HTMLResponse(build_page())


# ───────────────────────────── l'état, l'incident

def state(request: Request) -> Response:
    clinic = request.query_params.get("clinic", "E")
    species = request.query_params.get("espece", "chat")
    if clinic not in clinics.CLINICS or species not in SPECIES:
        return reply({"erreur": "clinique ou espèce inconnue"}, 400)
    with _lock:
        db = api_db()
        current = db.capacity(clinic, series_of(species))
        pending = db.pending()
        runs = db.runs(200)
    running = next((token for token, item in _runs.items() if not item["done"]), None)
    return reply({"cliniques": list(clinics.CLINICS), "clinique": clinic, "espece": species, "creneaux": current,
                  "creneaux_normaux": normal_capacity(clinic, species), "question": QUESTIONS[species],
                  "en_attente": len(pending), "executions": len(runs), "execution_en_cours": running})


async def incident(request: Request) -> Response:
    body = await request.json()
    clinic, species = body.get("clinique"), body.get("espece", "chat")
    if clinic not in clinics.CLINICS or species not in SPECIES:
        return reply({"erreur": "clinique ou espèce inconnue"}, 400)
    normal = normal_capacity(clinic, species)
    if body.get("retablir"):
        slots, source = normal, "simulation"
    else:
        slots, source = float(body.get("creneaux", normal)), "incident"
        if not 1 <= slots <= normal:
            return reply({"erreur": f"entre 1 et {normal:g} créneaux"}, 400)
    with _lock:
        api_db().set_capacity(clinic, series_of(species), slots, source)
    return reply({"creneaux": slots, "creneaux_normaux": normal})


# ───────────────────────────── lancer les agents, lire leurs étapes

def disease_of(question: str, species: str) -> str | None:
    """La maladie nommée dans la question, chez le chien : diabète ou Cushing. Sinon, tout le programme."""
    text = question.lower()
    if species != "chien" or ("cushing" in text) == ("diab" in text):
        return None
    return "cushing" if "cushing" in text else "diabete"


def _work(token: str, clinic: str, question: str, species: str) -> None:
    item = _runs[token]
    try:
        forecaster, llm = models()
        run = Run(db=Db(), llm=llm, forecaster=forecaster, clinic=clinic, question=question, species=species,
                  disease=disease_of(question, species),
                  on_step=lambda agent, kind, content: item["etapes"].append({"agent": agent, "kind": kind, "content": content}))
        item["run_id"] = run.run_id
        item["bilan"] = orchestrate(run)
        item["arret"] = run.stop is not None
        get_client().flush()
    except BaseException as error:  # noqa: BLE001 — l'erreur doit arriver jusqu'à la page
        item["erreur"] = str(error)[:400] or type(error).__name__
    finally:
        item["done"] = True


async def launch(request: Request) -> Response:
    body = await request.json()
    clinic, question, species = body.get("clinique"), (body.get("question") or "").strip(), body.get("espece", "chat")
    if clinic not in clinics.CLINICS or not question or species not in SPECIES:
        return reply({"erreur": "il faut une clinique et une question"}, 400)
    if any(not item["done"] for item in _runs.values()):
        return reply({"erreur": "une exécution est déjà en cours"}, 409)
    token = uuid.uuid4().hex[:12]
    _runs[token] = {"etapes": [], "done": False, "run_id": None, "bilan": None, "arret": False, "erreur": None}
    threading.Thread(target=_work, args=(token, clinic, question, species), daemon=True).start()
    return reply({"jeton": token})


def live(request: Request) -> Response:
    item = _runs.get(request.path_params["token"])
    if item is None:
        return reply({"erreur": "exécution inconnue"}, 404)
    since = int(request.query_params.get("depuis", 0))
    return reply({"etapes": item["etapes"][since:], "total": len(item["etapes"]), "fini": item["done"],
                  "run_id": item["run_id"], "arret": item["arret"], "erreur": item["erreur"]})


# ───────────────────────────── relire, décider, prouver

def _parse(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def runs(request: Request) -> Response:
    with _lock:
        rows = api_db().runs(40)
    out = []
    for row in rows:
        summary = _parse(row["bilan"]) if row["bilan"] else {}
        summary = summary if isinstance(summary, dict) else {}
        out.append({"run_id": row["run_id"], "debut": row["debut"], "clinique": summary.get("clinique"),
                    "espece": summary.get("espece"), "maladie": summary.get("maladie"), "demande": row["demande"] or None,
                    "issue": "question" if row["question"] else "campagne" if row["campagne"] else None,
                    "proposition_id": summary.get("proposition_id"), "cout_usd": summary.get("cout_usd"),
                    "termine": bool(row["bilan"])})
    return reply(out)


def run_steps(request: Request) -> Response:
    with _lock:
        steps = api_db().outputs(request.path_params["run_id"])
    return reply([{"agent": s["agent"], "kind": s["kind"], "content": _parse(s["content"])} for s in steps])


def pending(request: Request) -> Response:
    out = []
    with _lock:
        db = api_db()
        for item in db.pending():
            payload = _parse(item["payload"])
            entry = {"proposition_id": item["proposal_id"], "etat": item["last_event"], "run_id": item["run_id"],
                     "cree_le": item["created_at"], "contenu": payload}
            if item["last_event"] == "proposed":
                clinic, series = payload.get("clinique"), payload.get("serie")
                entry["historique"] = db.client.query(
                    f"SELECT week, value FROM {db.database}.clinic_weekly FINAL WHERE clinic = %(c)s AND series = %(s)s "
                    "AND source = 'simulation' ORDER BY week DESC LIMIT 52", parameters={"c": clinic, "s": series}).result_rows[::-1]
                entry["prevision"] = db.client.query(
                    f"SELECT week, q10, q50, q90, model, made_at FROM {db.database}.forecasts WHERE run_id = %(r)s "
                    "AND series = %(s)s ORDER BY week", parameters={"r": item["run_id"], "s": series}).result_rows
            out.append(entry)
        journal = db.client.query(
            f"SELECT at, proposal_id, event, actor FROM {db.database}.proposal_events ORDER BY at DESC LIMIT 12").result_rows
    return reply({"propositions": out, "journal": journal})


def forecast_of(request: Request) -> Response:
    """La prévision de Timestral d'une exécution, avec un an d'historique de la même série : le graphique du chat."""
    with _lock:
        db = api_db()
        rows = db.client.query(
            f"SELECT clinic, series, week, q10, q50, q90, model, made_at FROM {db.database}.forecasts WHERE run_id = %(r)s "
            "AND series LIKE 'bilans_seniors%%' ORDER BY series, week", parameters={"r": request.path_params["run_id"]}).result_rows
        if not rows:
            return reply({"historique": [], "prevision": []})
        clinic, series = rows[0][0], rows[0][1]
        history = db.client.query(
            f"SELECT week, value FROM {db.database}.clinic_weekly FINAL WHERE clinic = %(c)s AND series = %(s)s "
            "AND source = 'simulation' ORDER BY week DESC LIMIT 52", parameters={"c": clinic, "s": series}).result_rows[::-1]
    return reply({"historique": history, "prevision": [row[2:] for row in rows if row[1] == series]})


async def decide(request: Request) -> Response:
    body = await request.json()
    # La page n'a ni champ de nom ni champ de motif : le clic du vétérinaire vaut signature.
    proposal_id, action = body.get("proposition_id", ""), body.get("action")
    who = (body.get("qui") or "").strip() or "Vétérinaire"
    try:
        with _lock:
            db = api_db()
            if action == "valider":
                approval.approve(db, proposal_id, who)
                messages = approval.send_to_sandbox(db, proposal_id)
                return reply({"ok": True, "messages": len(messages)})
            if action == "ecarter":
                approval.reject(db, proposal_id, who, (body.get("motif") or "").strip() or "Écartée depuis la page")
                return reply({"ok": True})
    except approval.Refused as error:
        return reply({"erreur": str(error)}, 400)
    return reply({"erreur": "action inconnue"}, 400)


def proofs(request: Request) -> Response:
    out = {}
    for key, file in (("simule", "backtest.json"), ("reel", "backtest_reel.json"), ("avant", "decision_reelle_premier_essai.json"),
                      ("aveugle", "decision_calibree_reel_aveugle.json"), ("bilans", "decision_calibree_reel_bilans.json"), ("cas", "cas_retrospectif.json")):
        path = WEB.parent / "results" / file
        if path.exists():
            data = json.loads(path.read_text())
            out[key] = {k: v for k, v in data.items() if k not in ("detail", "sql", "familles", "par_serie")}
    return reply(out)


app = Starlette(routes=[
    Route("/", page),
    Route("/api/etat", state),
    Route("/api/incident", incident, methods=["POST"]),
    Route("/api/lancer", launch, methods=["POST"]),
    Route("/api/direct/{token}", live),
    Route("/api/executions", runs),
    Route("/api/executions/{run_id}", run_steps),
    Route("/api/en-attente", pending),
    Route("/api/prevision/{run_id}", forecast_of),
    Route("/api/decider", decide, methods=["POST"]),
    Route("/api/preuves", proofs),
])


def main() -> None:
    build_page()                                                     # échoue tout de suite si la page est mal formée
    threading.Thread(target=models, daemon=True).start()             # Timestral chauffe pendant qu'on ouvre la page
    print(f"Flair : http://localhost:{PORT}")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
