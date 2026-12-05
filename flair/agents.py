"""Les agents de Flair.

Mistral Large 4 orchestre : il écrit son plan, confie chaque étape à un agent, puis rend la décision.

    agent_donnees     lit l'historique en SQL (lecture seule, garde-fou)
    agent_prevision   appelle Timestral sur les séries lues en SQL, enregistre chaque prévision
    agent_critique    vérifie l'intervalle et le backtest avant que quiconque agisse
    agent_redacteur   prépare la campagne de rappel ; un humain la valide, rien n'est envoyé

Les nombres viennent de Timestral et de plan.py. Le modèle de langage choisit, explique et rédige.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from langfuse import get_client, observe

from flair import calibrated, guard, plan
from flair.llm import Reply, span, trace_safely

MAX_TURNS = 10
MAX_SERIES = 6
DEFAULT_SERIES = "bilans_seniors_chat"

# Un programme de dépistage par espèce : la série qui porte la décision, et ce qu'on cherche à voir venir.
SPECIES = {
    "chat": {"series": "bilans_seniors_chat", "animaux": "chats seniors",
             "mission": "dépister plus tôt l'insuffisance rénale du chat",
             "sujet": "chats seniors à risque rénal (perte de poids, valeur rénale jamais recontrôlée)"},
    "chien": {"series": "bilans_seniors_chien", "animaux": "chiens seniors",
              "mission": "dépister plus tôt le diabète et la maladie de Cushing du chien senior",
              "sujet": "chiens seniors qui boivent ou mangent trop sans bilan (diabète, maladie de Cushing)"},
}

# Chez le chien, deux maladies, deux listes d'animaux. La soif excessive précède les deux ; la glycémie non
# recontrôlée oriente vers le diabète, l'appétit augmenté vers la maladie de Cushing.
DISEASES = {
    "diabete": {"mission": "dépister plus tôt le diabète du chien senior",
                "sujet": "chiens seniors à risque de diabète (soif excessive sans bilan, glycémie jamais recontrôlée)",
                "signaux": ["GLYCEMIE_SANS_CONTROLE", "SOIF_SANS_BILAN"]},
    "cushing": {"mission": "dépister plus tôt la maladie de Cushing du chien senior",
                "sujet": "chiens seniors à risque de maladie de Cushing (appétit augmenté, soif excessive sans bilan)",
                "signaux": ["APPETIT_AUGMENTE", "SOIF_SANS_BILAN"]},
}


def program_of(species: str, disease: str | None = None) -> dict:
    """Le programme d'une exécution : celui de l'espèce, précisé par la maladie quand elle est nommée."""
    program = dict(SPECIES[species], signaux=None)
    if species == "chien" and disease in DISEASES:
        program.update(DISEASES[disease])
    return program


SCHEMA = """Base ClickHouse `{db}` (toujours préfixer les tables par `{db}.`) :
- {db}.clinic_weekly(clinic, series, week Date, value) : un comptage par clinique, série et semaine (lundi).
  Séries : consultations_chat_senior, bilans_seniors_chat, bilans_seniors_chien, diagnostics_renaux_chat,
  diagnostics_renaux_chien, analyses_sanguines, vaccinations_chat, epillets_chien, urgences, etc.
- {db}.clinic_capacity(clinic, series, slots_per_week) : créneaux de bilan par semaine.
- {db}.cats_at_risk(clinic, cat_key, as_of, age_years, score, signals Array(String), facts Array(String),
  last_weight_kg, weight_change_pct, species) : animaux signalés (species = 'chat' ou 'chien'), score décroissant
  = plus à risque. Toujours filtrer sur species.
- {db}.forecasts(run_id, made_at, model, clinic, series, origin, week, step, q10, q50, q90) : prévisions passées.
- {db}.backtests(backtest_id, clinic, series, origin, week, step, actual, q10, q50, q90, seasonal_naive, last_value).
Ajouter FINAL après clinic_weekly, clinic_capacity et cats_at_risk."""

ORCHESTRATOR_PROMPT = """Tu es l'orchestrateur de Flair, l'assistant du responsable d'une clinique vétérinaire.
Ta mission : prévoir l'activité, puis dire quoi faire, pour {mission}.
La décision porte sur la série `{series}` : c'est elle qu'il faut faire prévoir, critiquer et rédiger.
Dans cats_at_risk, les animaux concernés ont species = '{species}'.

Règles :
1. Commence par écrire ton plan en 3 à 5 étapes numérotées, en nommant l'agent de chaque étape.
2. Tu ne calcules et n'inventes aucun nombre : ils viennent des agents.
3. Ordre obligatoire : agent_prevision, puis agent_critique sur cette prévision, puis agent_redacteur.
   agent_donnees sert à vérifier UN point de l'historique : une seule demande, courte et précise, pas plus.
4. Si agent_critique répond « demander_humain », n'insiste pas : transmets sa question au vétérinaire.
5. Ta réponse finale, en français, en 3 phrases courtes, sans gras ni liste ni identifiant technique, écrite pour
   quelqu'un qui n'est pas vétérinaire (mots de tous les jours, aucun terme médical sans l'expliquer en trois mots) :
   la décision, dite ainsi : « A animaux à risque sont détectés. Rappelez-en N en priorité sur les 8 prochaines
   semaines, en commençant par les plus à risque. » (A = chats_signales_disponibles, N = recall_safe), puis la raison
   médicale (les signaux observés), sans parler de créneaux, de places ni de capacité, puis le rappel que rien n'est envoyé tant que le vétérinaire n'a pas validé.
   Tu écris pour un vétérinaire : jamais « q10 », « q50 », « q90 », « médiane » ni « quantile ».

Clinique concernée : {clinic}. Date du jour : {today}.
{schema}"""

DATA_PROMPT = """Tu es l'agent de données de Flair. Tu écris UNE requête SELECT ClickHouse qui répond à la demande.
Réponds uniquement par un JSON : {{"sql": "..."}}. Lecture seule, 200 lignes au plus.
{schema}"""

CRITIC_PROMPT = """Tu es l'agent critique de Flair. On te donne une prévision de Timestral (q10, médiane, q90), son
backtest et des contrôles chiffrés déjà faits. Dis si on peut agir dessus.
Réponds uniquement par un JSON : {"verdict": "ok" | "prudence" | "demander_humain", "raisons": ["..."],
"question": "la question à poser au vétérinaire si verdict = demander_humain, sinon chaîne vide"}.
Une liste « controles » vide veut dire que tous les contrôles chiffrés sont passés : ce n'est pas un défaut.
Deux raisons au plus, une phrase courte chacune, en français de tous les jours, compréhensible par quelqu'un qui
n'est pas vétérinaire : pas de nom de variable, pas de code, pas d'anglais, jamais « q10 », « q90 », « médiane » ni
« créneaux » (dis « les bilans de santé que la clinique peut faire »). La question, elle aussi, en mots simples et en
une seule phrase. N'invente aucun chiffre : cite ceux qu'on te donne."""

DRAFTER_PROMPT = """Tu es l'agent rédacteur de Flair. On te donne un plan chiffré de rappel d'animaux seniors à risque
(voir « sujet »). Rédige en français de tous les jours, compréhensible par quelqu'un qui n'est pas vétérinaire :
phrases courtes, aucun terme médical sans l'expliquer en trois mots (« reins fatigués », « trop de sucre dans le sang »).
Réponds uniquement par un JSON :
{"recommandation": "2 phrases, sur ce modèle : « A animaux à risque sont détectés. Rappelez-en N en priorité sur les
8 prochaines semaines, en commençant par les plus à risque. » (A = chats_signales_disponibles, N = recall_safe du plan), puis
les signaux qui les désignent. Ne parle ni de créneaux, ni de places, ni de capacité. Reprends exactement les nombres.
Jamais « q10 », « q50 », « q90 », « médiane » ni « quantile ».",
 "compromis": "1 phrase : ce qu'on risque dans chaque cas.",
 "message_proprietaire": "le SMS au propriétaire, 300 caractères au plus, sans diagnostic ni alarme, avec [NOM_ANIMAL] et [CLINIQUE]."}
N'ajoute aucun nombre qui n'est pas dans le plan."""

TOOLS = [
    {"type": "function", "function": {
        "name": "agent_donnees",
        "description": "Confie une question sur l'historique à l'agent de données. Il écrit et exécute une requête SQL en lecture seule.",
        "parameters": {"type": "object", "properties": {"demande": {"type": "string"}}, "required": ["demande"]}}},
    {"type": "function", "function": {
        "name": "agent_prevision",
        "description": "Fait prévoir par Timestral une ou plusieurs séries hebdomadaires de la clinique. Rend q10, médiane et q90 par semaine, et un identifiant de prévision.",
        "parameters": {"type": "object", "properties": {
            "series": {"type": "array", "items": {"type": "string"}},
            "horizon_semaines": {"type": "integer", "minimum": 1, "maximum": 26}},
            "required": ["series", "horizon_semaines"]}}},
    {"type": "function", "function": {
        "name": "agent_critique",
        "description": "Fait vérifier une prévision (intervalle, backtest, fraîcheur, capacité) avant toute action.",
        "parameters": {"type": "object", "properties": {"prevision_id": {"type": "string"}}, "required": ["prevision_id"]}}},
    {"type": "function", "function": {
        "name": "agent_redacteur",
        "description": "Prépare la campagne de rappel à partir d'une prévision déjà critiquée. La proposition attend la validation d'un humain.",
        "parameters": {"type": "object", "properties": {"prevision_id": {"type": "string"}}, "required": ["prevision_id"]}}},
]


@dataclass
class Run:
    db: object
    llm: object
    forecaster: object
    clinic: str
    question: str
    species: str = "chat"
    disease: str | None = None          # « diabete » ou « cushing » chez le chien ; sinon tout le programme de l'espèce
    today: date = field(default_factory=date.today)
    run_id: str = field(default_factory=lambda: "run-" + uuid.uuid4().hex[:10])
    forecasts: dict = field(default_factory=dict)
    critiques: dict = field(default_factory=dict)
    proposal_id: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    cost_known: bool = True
    steps: list = field(default_factory=list)
    stop: dict | None = None            # rempli quand les agents s'arrêtent pour poser une question
    numbers: object | None = None       # le plan chiffré de la proposition, quand il y en a une
    on_step: object | None = None       # appelé à chaque sortie d'agent : sert au front pour afficher en direct

    def chat(self, messages, **kwargs) -> Reply:
        reply = self.llm.chat(messages, **kwargs)
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        if reply.cost_usd is None:
            self.cost_known = False
        else:
            self.cost_usd += reply.cost_usd
        return reply

    def log(self, agent: str, kind: str, content: dict | str) -> None:
        """Chaque sortie d'agent est écrite dans ClickHouse, avec l'identifiant de sa trace Langfuse."""
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str)
        try:
            trace_id = get_client().get_current_trace_id() or ""
        except Exception:  # noqa: BLE001
            trace_id = ""
        self.steps.append({"agent": agent, "kind": kind, "content": content})
        if self.on_step is not None:
            try:
                self.on_step(agent, kind, content)
            except Exception:  # noqa: BLE001 — l'affichage ne doit jamais faire tomber une exécution
                pass
        self.db.save_output(self.run_id, datetime.now(timezone.utc), agent, kind, text, trace_id)


def _json(text: str) -> dict:
    """Lit le JSON d'un agent, même entouré d'une clôture de code."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[cleaned.find("{"):]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("pas de JSON dans la réponse")
    return json.loads(cleaned[start:end + 1])


def _has_number(text: str, value: int) -> bool:
    return re.search(rf"(?<!\d){value}(?!\d)", text) is not None


def _round(values) -> list[float]:
    return [round(float(value), 1) for value in values]


@observe(name="agent_donnees", as_type="agent", capture_input=False)
def data_agent(run: Run, demande: str) -> dict:
    trace_safely("update_current_span", input={"demande": demande})
    schema = SCHEMA.format(db=run.db.database)
    reply = run.chat([{"role": "system", "content": DATA_PROMPT.format(schema=schema)},
                      {"role": "user", "content": demande}], model=run.llm.worker, json_mode=True, effort="low")
    try:
        sql = guard.check_select(_json(reply.content)["sql"], run.db.database)
    except (ValueError, KeyError, TypeError) as error:
        result = {"erreur": f"requête refusée par le garde-fou : {error}"}
        run.log("agent_donnees", "refus", {"demande": demande, **result})
        return result
    try:
        rows = run.db.select(sql)
    except Exception as error:  # noqa: BLE001
        result = {"sql": sql, "erreur": f"la requête a échoué : {str(error)[:300]}"}
        run.log("agent_donnees", "erreur", {"demande": demande, **result})
        return result
    result = {"sql": sql, "lignes": rows[:50], "nombre_de_lignes": len(rows), "tronque": len(rows) > 50}
    run.log("agent_donnees", "lecture", {"demande": demande, **result})
    return result


@observe(name="agent_prevision", as_type="agent", capture_input=False)
def forecast_agent(run: Run, series: list[str], horizon_semaines: int = 8) -> dict:
    horizon = max(1, min(int(horizon_semaines), 26))
    names = list(dict.fromkeys(series))[:MAX_SERIES]
    trace_safely("update_current_span", input={"clinique": run.clinic, "series": names, "horizon_semaines": horizon})
    forecast_id = "prev-" + uuid.uuid4().hex[:8]
    out, raw, errors = {}, {}, {}
    made_at, model = None, None
    for name in names:
        weeks, values, sql = run.db.history(run.clinic, name)
        if len(values) < 60:
            errors[name] = f"historique trop court ({len(values)} semaines) ou série inconnue"
            continue
        with span("timestral.prevision", clinic=run.clinic, series=name, horizon_semaines=horizon,
                  semaines_de_contexte=len(values)) as traced:
            forecast = run.forecaster.forecast([values], horizon)
            traced.update(modele=forecast.model, faite_le=forecast.made_at.isoformat(timespec="seconds"),
                          mediane_totale=round(float(forecast.q(0.5)[0].sum()), 1))
        made_at, model = forecast.made_at, forecast.model
        with span("timestral.recalage", clinic=run.clinic, series=name, fenetres_passees=calibrated.WINDOWS) as traced:
            fitted = calibrated.total(run.forecaster, values, horizon)      # Timestral rejoué sur ses fenêtres passées
            traced.update(biais=round(fitted["biais"], 3), recale=fitted["recale"])
        last_week = date.fromisoformat(str(weeks[-1])[:10])
        future = [last_week + timedelta(days=7 * (step + 1)) for step in range(horizon)]
        q10, q50, q90 = forecast.q(0.1)[0], forecast.q(0.5)[0], forecast.q(0.9)[0]
        run.db.save_forecast([
            (run.run_id, forecast.made_at, forecast.model, run.clinic, name, future[0], future[step], step + 1,
             float(q10[step]), float(q50[step]), float(q90[step]), [float(level) for level in forecast.levels],
             [float(value) for value in forecast.quantiles[0, step]])
            for step in range(horizon)])
        recent = values[-8:]
        last_year = values[-52:-52 + horizon] if len(values) >= 52 + horizon else []
        raw[name] = {"q10": [float(v) for v in q10], "q50": [float(v) for v in q50], "q90": [float(v) for v in q90],
                     "recent_mean": sum(recent) / len(recent), "last_week": last_week,
                     "total": (fitted["q10"], fitted["q50"], fitted["q90"]),
                     "backtest": run.db.backtest_error(run.clinic, name)}
        out[name] = {
            "semaines": [{"semaine": str(week), "q10": round(float(a), 1), "q50": round(float(b), 1),
                          "q90": round(float(c), 1)} for week, a, b, c in zip(future, q10, q50, q90)],
            "total": {"q10": round(fitted["q10"], 1), "q50": round(fitted["q50"], 1), "q90": round(fitted["q90"], 1)},
            "total_brut_de_timestral": {key: round(value, 1) for key, value in fitted["brut"].items()},
            "recalage": {"fait": fitted["recale"], "biais": round(fitted["biais"], 3),
                         "methode": "Timestral rejoué sur ses 19 fenêtres passées ; biais et fourchette tirés de ses propres erreurs"},
            "moyenne_8_dernieres_semaines": round(raw[name]["recent_mean"], 1),
            "meme_periode_an_dernier": round(float(sum(last_year)), 1) if len(last_year) else None,
            "derniere_semaine_connue": str(last_week),
            "backtest": raw[name]["backtest"],
            "sql": sql,
        }
    if not out:
        result = {"erreur": "aucune série prévue", "details": errors}
        run.log("agent_prevision", "erreur", result)
        return result
    result = {"prevision_id": forecast_id, "clinique": run.clinic, "modele": model,
              "faite_le": made_at.isoformat(timespec="seconds"), "horizon_semaines": horizon, "series": out,
              "note": "le total est recalé sur les erreurs passées de Timestral pour cette série, quand l'historique suffit"}
    if errors:
        result["series_refusees"] = errors
    run.forecasts[forecast_id] = {"horizon": horizon, "raw": raw, "public": result}
    run.log("agent_prevision", "prevision", result)
    return result


def _target(run: Run, forecast_id: str) -> tuple[str, dict] | None:
    """La série sur laquelle porte la décision : les bilans seniors chat si elle a été prévue."""
    stored = run.forecasts.get(forecast_id)
    if not stored:
        return None
    wanted = SPECIES[run.species]["series"]
    name = wanted if wanted in stored["raw"] else next(iter(stored["raw"]))
    return name, stored["raw"][name]


@observe(name="agent_critique", as_type="evaluator", capture_input=False)
def critic_agent(run: Run, prevision_id: str) -> dict:
    trace_safely("update_current_span", input={"prevision_id": prevision_id})
    target = _target(run, prevision_id)
    if target is None:
        return {"erreur": f"prévision inconnue : {prevision_id}. Appelle d'abord agent_prevision."}
    name, raw = target
    slots = run.db.capacity(run.clinic, name)
    checks = plan.flags(q10=raw["q10"], q50=raw["q50"], q90=raw["q90"], recent_mean=raw["recent_mean"],
                        days_since_last_week=(run.today - raw["last_week"]).days, backtest=raw["backtest"],
                        slots_per_week=slots, total=raw["total"])
    measured = plan.worst("ok", *[check["gravite"] for check in checks])
    weeks = len(raw["q50"])
    facts = {"serie": name, "total": run.forecasts[prevision_id]["public"]["series"][name]["total"],
             "total_des_8_dernieres_semaines": round(raw["recent_mean"] * weeks, 1),
             "creneaux_sur_la_periode": None if slots is None else round(slots * weeks),
             "unite": f"tous ces nombres sont des totaux sur {weeks} semaines, comparables entre eux",
             "backtest": raw["backtest"], "controles": checks, "verdict_des_controles": measured}
    reply = run.chat([{"role": "system", "content": CRITIC_PROMPT},
                      {"role": "user", "content": json.dumps(facts, ensure_ascii=False, default=str)}],
                     model=run.llm.worker, json_mode=True, effort="low")
    try:
        opinion = _json(reply.content)
        said = opinion.get("verdict") if opinion.get("verdict") in plan.ORDER else "prudence"
        reasons = [str(reason) for reason in opinion.get("raisons", [])][:5]
        question = str(opinion.get("question") or "")
    except (ValueError, TypeError):
        said, reasons, question = "prudence", ["réponse du critique illisible : prudence par défaut"], ""
    verdict = plan.worst(measured, said)          # le critique peut durcir les contrôles, jamais les adoucir
    if verdict == "demander_humain" and not question:
        details = "; ".join(c["fait"] for c in checks if c["gravite"] == "demander_humain") or "; ".join(reasons)
        question = "La prévision n'est pas assez sûre pour agir : " + (details or "vérification demandée par le critique")
    result = {"prevision_id": prevision_id, "serie": name, "verdict": verdict, "controles": checks,
              "raisons": reasons, "question": question if verdict == "demander_humain" else ""}
    run.critiques[prevision_id] = result
    if verdict == "demander_humain" and run.stop is None:
        _record_stop(run, name, raw, result)
        result = {**result, "proposition_id": run.proposal_id,
                  "consigne": "Arrêt enregistré. N'appelle plus aucun agent et ne propose aucun nombre de rappels : "
                              "transmets la question au vétérinaire."}
    trace_safely("score_current_trace", name="verdict_critique",
                 value={"ok": 1.0, "prudence": 0.5, "demander_humain": 0.0}[verdict], comment="; ".join(reasons)[:500])
    if raw["backtest"]:
        trace_safely("score_current_trace", name="backtest_vs_saisonniere", value=float(raw["backtest"]["vs_saisonniere"]),
                     comment="erreur de Timestral ÷ erreur de « même semaine l'an dernier » ; sous 1 = meilleur")
    run.log("agent_critique", "critique", result)
    return result


def _record_stop(run: Run, name: str, raw: dict, critique: dict) -> None:
    """Les agents s'arrêtent : la question part au vétérinaire, sans campagne ni nombre de rappels."""
    proposal_id = "prop-" + uuid.uuid4().hex[:8]
    payload = {"clinique": run.clinic, "espece": run.species, "serie": name, "question": critique["question"],
               "controles": critique["controles"]}
    run.db.add_event(proposal_id, run.run_id, datetime.now(timezone.utc), "question", "agent_critique",
                     json.dumps(payload, ensure_ascii=False, default=str))
    run.proposal_id = proposal_id
    low, median, high = raw["total"]
    slots = run.db.capacity(run.clinic, name)
    run.stop = {"question": critique["question"], "serie": name, "demande": (round(low), round(median), round(high)),
                "creneaux": None if slots is None else int(round(slots * len(raw["q50"]))),
                "faits": [check["fait"] for check in critique["controles"] if check["gravite"] == "demander_humain"]}
    run.log("agent_critique", "question", {"proposition_id": proposal_id, "question_au_veterinaire": critique["question"]})


def _fallback_text(numbers: plan.CapacityPlan) -> str:
    return f"Rappelez {numbers.recall_safe} propriétaires en priorité sur les 8 prochaines semaines, en commençant par les animaux les plus à risque."


@observe(name="agent_redacteur", as_type="agent", capture_input=False)
def drafter_agent(run: Run, prevision_id: str) -> dict:
    trace_safely("update_current_span", input={"prevision_id": prevision_id})
    critique = run.critiques.get(prevision_id)
    target = _target(run, prevision_id)
    if target is None or critique is None:
        return {"erreur": "il faut une prévision passée par agent_critique avant de rédiger."}
    name, raw = target
    if run.stop is not None or critique["verdict"] == "demander_humain":
        if run.stop is None:
            _record_stop(run, name, raw, critique)
        return {"statut": "arret", "proposition_id": run.proposal_id, "question_au_veterinaire": run.stop["question"],
                "consigne": "Aucune campagne n'est proposée. Ne propose aucun nombre de rappels : transmets la question."}
    slots = run.db.capacity(run.clinic, name)
    if slots is None:
        return {"erreur": f"aucune capacité connue pour {name} à la clinique {run.clinic}"}
    numbers = plan.capacity_plan(raw["q10"], raw["q50"], raw["q90"], slots, total=raw["total"])
    program = program_of(run.species, run.disease)
    cats = (run.db.top_cats(run.clinic, max(numbers.recall_at_median, 1), run.species, program["signaux"])
            if program["signaux"] else run.db.top_cats(run.clinic, max(numbers.recall_at_median, 1), run.species))
    brief = {"clinique": run.clinic, "espece": run.species, "sujet": program["sujet"], "serie": name, "plan": numbers.as_dict(), "verdict_du_critique": critique["verdict"],
             "raisons_du_critique": critique["raisons"], "chats_signales_disponibles": len(cats),
             "exemples": [{"score": cat["score"], "faits": cat["facts"]} for cat in cats[:3]]}
    reply = run.chat([{"role": "system", "content": DRAFTER_PROMPT},
                      {"role": "user", "content": json.dumps(brief, ensure_ascii=False, default=str)}],
                     model=run.llm.worker, json_mode=True, effort="low")
    draft, corrected = {}, False
    try:
        parsed = _json(reply.content)
        draft = parsed if isinstance(parsed, dict) else {}
        text = str(draft["recommandation"])
        if not _has_number(text, numbers.recall_safe):
            raise ValueError("les nombres du plan ne sont pas dans la recommandation")
    except (ValueError, KeyError, TypeError):
        draft = {**draft, "recommandation": _fallback_text(numbers)}     # les nombres priment sur la prose
        corrected = True
    payload = {
        "clinique": run.clinic, "espece": run.species, "maladie": run.disease, "serie": name, "prevision_id": prevision_id, "plan": numbers.as_dict(),
        "recommandation": draft["recommandation"], "compromis": str(draft.get("compromis", "")),
        "message_proprietaire": str(draft.get("message_proprietaire", ""))[:400],
        "texte_corrige_par_le_garde_fou": corrected, "verdict_du_critique": critique["verdict"],
        "raisons_du_critique": critique["raisons"],
        "hypothese": f"{round(100 * numbers.response_rate)} % des propriétaires rappelés prennent rendez-vous (à remplacer par le taux réel de la clinique)",
        "chats_a_rappeler_d_abord": cats[:numbers.recall_safe], "chats_ensuite": cats[numbers.recall_safe:],
    }
    proposal_id = "prop-" + uuid.uuid4().hex[:8]
    run.db.add_event(proposal_id, run.run_id, datetime.now(timezone.utc), "proposed", "agent_redacteur",
                     json.dumps(payload, ensure_ascii=False, default=str))
    run.proposal_id = proposal_id
    run.numbers = numbers
    result = {"statut": "en_attente_de_validation", "proposition_id": proposal_id, "plan": numbers.as_dict(),
              "recommandation": payload["recommandation"], "compromis": payload["compromis"],
              "hypothese": payload["hypothese"], "chats_signales_disponibles": len(cats),
              "trois_premiers_chats": [{"score": cat["score"], "faits": cat["facts"]} for cat in cats[:3]],
              "animaux_a_rappeler_d_abord": [{"cle": cat["cat_key"], "score": cat["score"], "faits": cat["facts"],
                                             "pesees_il_y_a_mois": list(cat.get("weight_months_ago") or []),
                                             "poids_kg": [round(float(w), 2) for w in cat.get("weights_kg") or []]} for cat in cats[:5]],
              "rappel": "Rien n'est envoyé : la proposition attend la validation du vétérinaire."}
    run.log("agent_redacteur", "proposition", result)
    return result


def _dispatch(run: Run, name: str, arguments: dict) -> dict:
    try:
        if name == "agent_donnees":
            return data_agent(run, str(arguments["demande"]))
        if name == "agent_prevision":
            return forecast_agent(run, list(arguments["series"]), int(arguments.get("horizon_semaines", 8)))
        if name == "agent_critique":
            return critic_agent(run, str(arguments["prevision_id"]))
        if name == "agent_redacteur":
            return drafter_agent(run, str(arguments["prevision_id"]))
    except (KeyError, TypeError, ValueError) as error:
        return {"erreur": f"arguments invalides pour {name} : {error}"}
    return {"erreur": f"agent inconnu : {name}"}


def _without_plan(text: str) -> str:
    """La réponse finale sans la redite du plan : les paragraphes de tête en liste numérotée sont retirés."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    while len(paragraphs) > 1 and re.match(r"(?i)^(plan\b|\d+[.)]\s)", paragraphs[0]):
        paragraphs.pop(0)
    return "\n\n".join(paragraphs)


def _checked_decision(run: Run, text: str) -> str:
    """Dernier garde-fou : la décision rendue ne peut pas contredire ce que les agents ont établi.

    - Les agents se sont arrêtés : le texte du modèle est écarté (et gardé pour relecture), la décision
      est la question posée au vétérinaire, sans aucun nombre de rappels.
    - Une campagne est proposée : le nombre à rappeler en priorité doit figurer dans le texte, sinon on l'ajoute.
    """
    if run.stop is not None:
        if text:
            run.log("orchestrateur", "texte_ecarte", text)
        low, median, high = run.stop["demande"]
        slots = run.stop["creneaux"]
        return ("Les agents se sont arrêtés : aucune campagne de rappel n'est proposée, personne n'est rappelé. "
                f"Timestral prévoit {median} bilans de santé sur 8 semaines (entre {low} et {high}). "
                + " ".join(fact[0].upper() + fact[1:] + "." for fact in run.stop["faits"])
                + f" Question au vétérinaire : {run.stop['question']} Rien n'est envoyé.")
    text = _without_plan(text)
    if run.proposal_id is None:
        return "Exécution incomplète : aucun agent n'a produit de proposition, rien n'est à valider.\n\n" + text
    if run.numbers is not None and not _has_number(text, run.numbers.recall_safe):
        text += ("\n\nRappel chiffré du plan : " + _fallback_text(run.numbers)
                 + " Rien n'est envoyé tant que le vétérinaire n'a pas validé.")
    return text


@observe(name="flair.run", capture_input=False)
def orchestrate(run: Run) -> dict:
    trace_safely("update_current_span", input={"clinique": run.clinic, "question": run.question, "run_id": run.run_id})
    program = program_of(run.species, run.disease)
    system = ORCHESTRATOR_PROMPT.format(clinic=run.clinic, today=run.today.isoformat(), mission=program["mission"],
                                        series=program["series"], species=run.species,
                                        schema=SCHEMA.format(db=run.db.database))
    messages = [{"role": "system", "content": system}, {"role": "user", "content": run.question}]
    run.log("utilisateur", "demande", run.question)          # la question posée, pour relire la conversation
    decision, planned, nudges = "", False, 0
    for _ in range(MAX_TURNS):
        reply = run.chat(messages, model=run.llm.orchestrator, tools=TOOLS)
        unfinished = not reply.calls and run.proposal_id is None and run.stop is None and nudges < 2
        if reply.content and not planned and (reply.calls or unfinished):
            run.log("orchestrateur", "plan", reply.content)
            planned = True
        if unfinished:
            # Il arrive que le modèle décrive ses appels en texte au lieu de les faire : on le lui dit.
            nudges += 1
            run.log("orchestrateur", "relance", "aucun agent appelé : relance")
            messages.append({"role": "assistant", "content": reply.content or ""})
            messages.append({"role": "user", "content": "Tu n'as appelé aucun agent. Utilise les outils (agent_prevision, "
                             "agent_critique, agent_redacteur) pour exécuter ton plan, au lieu de les décrire en texte."})
            continue
        if not reply.calls:
            decision = reply.content
            break
        messages.append({"role": "assistant", "content": reply.content or "", "tool_calls": [
            {"id": call.id, "type": "function", "function": {"name": call.name, "arguments": json.dumps(call.arguments, ensure_ascii=False)}}
            for call in reply.calls]})
        for call in reply.calls:
            result = _dispatch(run, call.name, call.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": json.dumps(result, ensure_ascii=False, default=str)})
        if run.stop is not None:
            decision = ""                                  # la décision d'un arrêt est écrite par _checked_decision
            break
    else:
        decision = "Arrêt : trop d'étapes sans conclusion. Aucune proposition n'a été validée ni envoyée."
    decision = _checked_decision(run, decision)
    run.log("orchestrateur", "decision", decision)
    try:
        client = get_client()
        trace_id = client.get_current_trace_id() or ""
        trace_url = client.get_trace_url(trace_id=trace_id) if trace_id else ""
    except Exception:  # noqa: BLE001
        trace_id, trace_url = "", ""
    summary = {"run_id": run.run_id, "clinique": run.clinic, "espece": run.species, "maladie": run.disease, "decision": decision,
               "proposition_id": run.proposal_id,
               "jetons_entree": run.tokens_in, "jetons_sortie": run.tokens_out,
               "cout_usd": round(run.cost_usd, 5) if run.cost_known else None,
               "trace_id": trace_id, "trace_url": trace_url or ""}
    run.log("orchestrateur", "bilan", summary)
    trace_safely("update_current_span", output=summary)
    if run.cost_known:
        trace_safely("score_current_trace", name="cout_usd", value=round(run.cost_usd, 5))
    return summary
