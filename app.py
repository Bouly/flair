"""Le front de Flair : toute la démo se fait ici, sans ligne de commande.

    uv run streamlit run app.py

Quatre onglets : demander (lancer les agents, injecter un incident), voir ce que les agents ont
fait, décider (le vétérinaire valide ou écarte), et les preuves (backtests et vérifications).
Rien n'est envoyé d'ici : une proposition validée va au bac à sable.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
from langfuse import get_client

from flair import approval, clinics
from flair.agents import Run, orchestrate
from flair.run import QUESTION
from flair.store import Db

SERIES = "bilans_seniors_chat"
AGENTS = {"orchestrateur": "Orchestrateur · Mistral Large 4", "agent_donnees": "Agent de données",
          "agent_prevision": "Agent de prévision · Timestral", "agent_critique": "Agent critique",
          "agent_redacteur": "Agent rédacteur"}

st.set_page_config(page_title="Flair", layout="wide")


@st.cache_resource
def database() -> Db:
    return Db()


@st.cache_resource(show_spinner="Chargement de Timestral…")
def forecaster():
    from flair.forecast import Forecaster

    return Forecaster()


@st.cache_resource
def language_model():
    from flair.llm import MistralLLM

    return MistralLLM()


@st.cache_data
def normal_capacity() -> dict:
    return {(clinic, series): slots for clinic, series, slots in clinics.capacity(clinics.simulate())}


db = database()
name = db.database


def load(content):
    try:
        return json.loads(content) if isinstance(content, str) else content
    except ValueError:
        return content


def show_step(agent: str, kind: str, content) -> None:
    """Affiche une sortie d'agent. Sert en direct pendant une exécution et pour relire une exécution passée."""
    content = load(content)
    title = AGENTS.get(agent, agent)
    if kind == "plan":
        st.markdown(f"**{title} — son plan**")
        st.markdown(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
    elif kind == "lecture":
        st.markdown(f"**{title}** — {content['nombre_de_lignes']} lignes lues dans ClickHouse")
        st.code(content["sql"], language="sql")
    elif kind == "prevision":
        st.markdown(f"**{title}** — `{content['modele']}`, faite le {content['faite_le']}, "
                    f"horizon {content['horizon_semaines']} semaines")
        rows = []
        for series, item in content["series"].items():
            fitted = item.get("recalage") or {}
            rows.append({"série": series, "q10": item["total"]["q10"], "médiane": item["total"]["q50"],
                         "q90": item["total"]["q90"], "même période l'an dernier": item.get("meme_periode_an_dernier"),
                         "recalé": "oui" if fitted.get("fait") else "non", "biais corrigé": fitted.get("biais")})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        first = next(iter(content["series"].values()))
        with st.expander("Le SQL qui a sorti l'historique"):
            st.code(first["sql"], language="sql")
    elif kind == "critique":
        verdict = content["verdict"]
        (st.success if verdict == "ok" else st.warning if verdict == "prudence" else st.error)(
            f"{title} — verdict : {verdict}")
        for reason in content.get("raisons", []):
            st.markdown(f"- {reason}")
        for check in content.get("controles", []):
            st.markdown(f"- contrôle chiffré : {check['fait']}")
    elif kind == "proposition":
        numbers = content["plan"]
        st.markdown(f"**{title}** — proposition `{content['proposition_id']}`, en attente de validation")
        a, b, c = st.columns(3)
        a.metric("Créneaux sur la période", numbers["slots_total"])
        b.metric("À rappeler, sûr (couvre le q90)", numbers["recall_safe"])
        c.metric("À rappeler, à la médiane", numbers["recall_at_median"])
        st.markdown(content["recommandation"])
        if content.get("compromis"):
            st.caption(content["compromis"])
    elif kind == "question":
        st.error(f"{title} — les agents s'arrêtent et posent une question au vétérinaire")
        st.markdown(content.get("question_au_veterinaire", ""))
    elif kind == "decision":
        st.markdown(f"**{title} — la décision**")
        st.info(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
    elif kind == "bilan":
        a, b, c = st.columns(3)
        a.metric("Jetons en entrée", f"{content['jetons_entree']:,}".replace(",", " "))
        b.metric("Jetons en sortie", f"{content['jetons_sortie']:,}".replace(",", " "))
        c.metric("Coût", "inconnu" if content.get("cout_usd") is None else f"{content['cout_usd']:.3f} $")
        if content.get("trace_url"):
            st.link_button("Ouvrir la trace de cette exécution dans Langfuse", content["trace_url"])
    elif kind == "relance":
        st.caption(f"{title} — n'avait appelé aucun agent : relancé par le code.")
    elif kind == "texte_ecarte":
        with st.expander("Texte du modèle écarté par le garde-fou (les agents s'étaient arrêtés)"):
            st.write(content)
    else:
        st.caption(f"{title} — {kind}")
        st.write(content)


st.title("Flair")
st.caption("Voir venir l'insuffisance rénale du chat : Timestral prévoit, les agents proposent, le vétérinaire décide. "
           "Les cliniques A à H de cette démo sont simulées.")
who = st.sidebar.text_input("Votre nom (obligatoire pour décider)", "")
st.sidebar.markdown("**Rien n'est envoyé.** Une proposition validée part au bac à sable.")

ask, done, decide, proof = st.tabs(["1 · Demander", "2 · Ce que les agents ont fait", "3 · Décider", "4 · Les preuves"])

# ───────────────────────────────────────── 1 · Demander
with ask:
    left, right = st.columns([2, 1])
    with right:
        clinic = st.selectbox("Clinique", list(clinics.CLINICS), index=list(clinics.CLINICS).index("E"))
        normal = normal_capacity()[(clinic, SERIES)]
        current = db.capacity(clinic, SERIES)
        st.metric("Créneaux de bilan senior chat par semaine", f"{current:g}",
                  delta=None if current == normal else f"{current - normal:g} par rapport à la normale")
        st.markdown("**Injecter un événement**")
        slots = st.number_input("Un vétérinaire est absent : créneaux restants par semaine", min_value=1.0,
                                max_value=float(normal), value=float(max(1, round(normal * 0.65))), step=1.0)
        a, b = st.columns(2)
        if a.button("Appliquer", use_container_width=True):
            db.set_capacity(clinic, SERIES, slots, "incident")
            st.rerun()
        if b.button("Rétablir", use_container_width=True):
            db.set_capacity(clinic, SERIES, normal, "simulation")
            st.rerun()
    with left:
        question = st.text_area("La question posée aux agents", QUESTION, height=110)
        if st.button("Lancer les agents", type="primary"):
            with st.status("Les agents travaillent… environ une minute", expanded=True) as status:
                run = Run(db=db, llm=language_model(), forecaster=forecaster(), clinic=clinic, question=question,
                          on_step=lambda agent, kind, content: (show_step(agent, kind, content), st.divider()))
                summary = orchestrate(run)
                get_client().flush()
                status.update(label=f"Terminé — exécution {run.run_id}", state="complete")
            st.session_state["last_run"] = run.run_id
            if run.stop is not None:
                st.error("Les agents se sont arrêtés : la question est dans l'onglet « 3 · Décider ».")
            elif summary["proposition_id"]:
                st.success("Une proposition attend le vétérinaire dans l'onglet « 3 · Décider ».")

# ───────────────────────────────────────── 2 · Ce que les agents ont fait
with done:
    runs = db.runs()
    if not runs:
        st.info("Aucune exécution enregistrée. Lancez les agents dans le premier onglet.")
    else:
        labels = {}
        for item in runs:
            summary = load(item["bilan"]) if item["bilan"] else {}
            clinic_label = summary.get("clinique", "?") if isinstance(summary, dict) else "?"
            outcome = "sans proposition" if not (isinstance(summary, dict) and summary.get("proposition_id")) else summary["proposition_id"]
            labels[item["run_id"]] = f"{item['debut']:%H:%M} UTC · clinique {clinic_label} · {outcome} · {item['run_id']}"
        ids = list(labels)
        preferred = st.session_state.get("last_run")
        chosen = st.selectbox("Exécution (tout est relu dans ClickHouse, rien n'est recalculé)", ids,
                              index=ids.index(preferred) if preferred in ids else 0, format_func=labels.get)
        for step in db.outputs(chosen):
            show_step(step["agent"], step["kind"], step["content"])
            st.divider()

# ───────────────────────────────────────── 3 · Décider
with decide:
    pending = db.pending()
    if not pending:
        st.info("Aucune proposition en attente.")
    for item in pending:
        payload = json.loads(item["payload"])
        proposal_id = item["proposal_id"]
        clinic_of, series = payload.get("clinique", "?"), payload.get("serie", "")
        st.subheader(f"Clinique {clinic_of} · {proposal_id}")

        if item["last_event"] == "question":
            st.error("Les agents se sont arrêtés et vous posent une question.")
            st.write(payload.get("question", ""))
            for check in payload.get("controles", []):
                st.write(f"- {check['fait']}")
            reason = st.text_input("Votre réponse ou le motif", key=f"reason-{proposal_id}")
            if st.button("Classer", key=f"close-{proposal_id}"):
                try:
                    approval.reject(db, proposal_id, who, reason)
                    st.rerun()
                except approval.Refused as error:
                    st.error(str(error))
            st.divider()
            continue

        numbers = payload["plan"]
        left, right = st.columns([3, 2])
        with left:
            history = db.client.query(
                f"SELECT week, value FROM {name}.clinic_weekly FINAL WHERE clinic = %(c)s AND series = %(s)s "
                "AND week >= today() - INTERVAL 52 WEEK ORDER BY week", parameters={"c": clinic_of, "s": series}).result_rows
            forecast = db.client.query(
                f"SELECT week, q10, q50, q90, model, made_at FROM {name}.forecasts WHERE run_id = %(r)s AND series = %(s)s "
                "ORDER BY week", parameters={"r": item["run_id"], "s": series}).result_rows
            chart = pd.DataFrame({"semaine": [row[0] for row in history], "réel": [row[1] for row in history]}).set_index("semaine")
            if forecast:
                future = pd.DataFrame({"semaine": [row[0] for row in forecast], "q10": [row[1] for row in forecast],
                                       "médiane": [row[2] for row in forecast], "q90": [row[3] for row in forecast]}).set_index("semaine")
                chart = pd.concat([chart, future])
                st.caption(f"{series} par semaine — prévision de {forecast[0][4]}, faite le {forecast[0][5]:%d/%m/%Y à %H:%M} UTC. "
                           "La courbe montre la prévision brute par semaine ; les totaux à droite sont recalés.")
            st.line_chart(chart)
        with right:
            st.metric("Créneaux sur la période", numbers["slots_total"])
            a, b, c = st.columns(3)
            a.metric("Demande q10", f"{numbers['demand_q10']:.0f}")
            b.metric("Demande médiane", f"{numbers['demand_q50']:.0f}")
            c.metric("Demande q90", f"{numbers['demand_q90']:.0f}")
            d, e = st.columns(2)
            d.metric("À rappeler, sûr (couvre le q90)", numbers["recall_safe"])
            e.metric("À rappeler, à la médiane", numbers["recall_at_median"])

        st.markdown(f"**Recommandation.** {payload['recommandation']}")
        if payload.get("compromis"):
            st.markdown(f"**Compromis.** {payload['compromis']}")
        st.caption(f"Hypothèse : {payload['hypothese']}. Avis du critique : {payload['verdict_du_critique']}"
                   + (f" — {'; '.join(payload['raisons_du_critique'])}" if payload.get("raisons_du_critique") else ""))
        if payload.get("texte_corrige_par_le_garde_fou"):
            st.caption("Le texte du modèle ne reprenait pas les nombres du plan : il a été remplacé par la phrase type.")

        first = payload.get("chats_a_rappeler_d_abord", [])
        with st.expander(f"Les {len(first)} chats à rappeler d'abord", expanded=True):
            st.dataframe(pd.DataFrame([{"chat": cat["cat_key"], "score": cat["score"], "faits": " · ".join(cat["facts"])}
                                       for cat in first]), hide_index=True, use_container_width=True)
        with st.expander("Message proposé au propriétaire"):
            st.write(payload.get("message_proprietaire", ""))

        yes, no = st.columns(2)
        with yes:
            if st.button("Valider", key=f"approve-{proposal_id}", type="primary"):
                try:
                    approval.approve(db, proposal_id, who)
                    messages = approval.send_to_sandbox(db, proposal_id)
                    st.success(f"Validé par {who}. {len(messages)} messages préparés au bac à sable, aucun envoi réel.")
                except approval.Refused as error:
                    st.error(str(error))
        with no:
            reason = st.text_input("Motif (obligatoire pour écarter)", key=f"reason-{proposal_id}")
            if st.button("Écarter", key=f"reject-{proposal_id}"):
                try:
                    approval.reject(db, proposal_id, who, reason)
                    st.rerun()
                except approval.Refused as error:
                    st.error(str(error))
        st.divider()

    st.subheader("Journal des décisions")
    journal = db.client.query(
        f"SELECT at, proposal_id, event, actor FROM {name}.proposal_events ORDER BY at DESC LIMIT 30").result_rows
    st.dataframe(pd.DataFrame(journal, columns=["quand", "proposition", "événement", "par"]), hide_index=True,
                 use_container_width=True)

# ───────────────────────────────────────── 4 · Les preuves
with proof:
    def result(file: str) -> dict | None:
        path = Path("results") / file
        return json.loads(path.read_text()) if path.exists() else None

    st.markdown("Chaque protocole a été écrit et poussé **avant** l'exécution (`PREREG.md`). "
                "Sous 1, Timestral fait moins d'erreur que la référence.")

    simulated, real = result("backtest.json"), result("backtest_reel.json")
    if simulated and real:
        st.subheader("1 · Timestral prévoit-il mieux que les réflexes d'une clinique ?")
        st.dataframe(pd.DataFrame([
            {"": "Séries, semaines notées", "Séries simulées": f"{simulated['series']} séries, {simulated['semaines_notees']} semaines",
             "Séries réelles (2 cliniques)": f"{real['series']} séries, {real['semaines_notees']} semaines"},
            {"": "Face à « même semaine l'an dernier »", "Séries simulées": simulated["erreur_relative_vs_saisonniere"],
             "Séries réelles (2 cliniques)": real["erreur_relative_vs_saisonniere"]},
            {"": "Face à « moyenne des 8 dernières semaines »", "Séries simulées": simulated["erreur_relative_vs_recente"],
             "Séries réelles (2 cliniques)": real["erreur_relative_vs_recente"]},
            {"": "Fourchette q10-q90 (attendu 80 %)", "Séries simulées": f"{100 * simulated['couverture_q10_q90']:.1f} %",
             "Séries réelles (2 cliniques)": f"{100 * real['couverture_q10_q90']:.1f} %"},
        ]).astype(str), hide_index=True, use_container_width=True)

    first, blind, tuned = (result("decision_reelle_premier_essai.json"), result("decision_calibree_reel_aveugle.json"),
                           result("decision_calibree_reel_bilans.json"))
    if first and blind and tuned:
        st.subheader("2 · Le nombre « sûr » l'est-il vraiment ? Vérifié sur de vrais bilans")
        a, b, c = st.columns(3)
        a.metric("Avant correction : total réel sous le q90", f"{100 * first['part_sous_q90']:.0f} %", "attendu 90 %",
                 delta_color="off")
        b.metric("Après recalage, sur les mêmes décisions", f"{100 * tuned['recale']['sous_q90']:.0f} %", "attendu 90 %",
                 delta_color="off")
        c.metric("Après recalage, à l'aveugle", f"{100 * blind['recale']['sous_q90']:.0f} %",
                 f"{blind['decisions']} décisions jamais regardées", delta_color="off")
        st.dataframe(pd.DataFrame([
            {"": "Test à l'aveugle : total réel sous le q90 (attendu 90 %)",
             "Timestral brut": f"{100 * blind['brut']['sous_q90']:.0f} %", "Recalé": f"{100 * blind['recale']['sous_q90']:.0f} %"},
            {"": "Test à l'aveugle : sous la médiane (attendu 50 %)",
             "Timestral brut": f"{100 * blind['brut']['sous_mediane']:.0f} %", "Recalé": f"{100 * blind['recale']['sous_mediane']:.0f} %"},
            {"": "Bilans seniors déjà vus : sous le q90",
             "Timestral brut": f"{100 * tuned['brut']['sous_q90']:.0f} %", "Recalé": f"{100 * tuned['recale']['sous_q90']:.0f} %"},
            {"": "Bilans seniors déjà vus : sous la médiane",
             "Timestral brut": f"{100 * tuned['brut']['sous_mediane']:.0f} %", "Recalé": f"{100 * tuned['recale']['sous_mediane']:.0f} %"},
        ]), hide_index=True, use_container_width=True)

    st.subheader("3 · Ce qui n'a pas marché")
    st.markdown(
        "- **La prévision chat par chat** : sur des courbes de poids à trous, Timestral ne battait pas une simple droite. "
        "Flair prévoit donc par clinique et cible par animal.\n"
        "- **Sur les chats seniors**, Timestral ne bat pas la moyenne des 8 dernières semaines.\n"
        "- **Timestral-209M** donne les mêmes résultats que le 28M : le défaut ne venait pas de la taille du modèle.\n"
        "- **Le recalage a un prix** : la fourchette s'élargit, donc le nombre « sûr » baisse. Pour la clinique B, il tombe à zéro.\n"
        "- **Le test à l'aveugle est petit** : deux cliniques, une année.\n"
        "- **La démo tourne sur des données simulées** ; les vérifications ci-dessus, elles, sont sur du réel.")
