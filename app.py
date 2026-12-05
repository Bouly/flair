"""La page du vétérinaire : la prévision, la proposition des agents, et la décision humaine.

    uv run streamlit run app.py

Volontairement simple. Rien n'est envoyé d'ici : une proposition validée va au bac à sable.
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from flair import approval
from flair.store import Db

st.set_page_config(page_title="Flair", layout="wide")


@st.cache_resource
def database() -> Db:
    return Db()


db = database()
name = db.database

st.title("Flair")
st.caption("Voir venir l'insuffisance rénale du chat : Timestral prévoit, les agents proposent, le vétérinaire décide. "
           "Données simulées.")

who = st.sidebar.text_input("Votre nom (obligatoire pour décider)", "")
st.sidebar.markdown("**Rien n'est envoyé.** Une proposition validée part au bac à sable.")

pending = db.pending()
if not pending:
    st.info("Aucune proposition en attente. Lancez une exécution : `uv run python -m flair.run --clinic B`.")

for item in pending:
    payload = json.loads(item["payload"])
    proposal_id = item["proposal_id"]
    clinic, series = payload.get("clinique", "?"), payload.get("serie", "")
    st.divider()
    st.subheader(f"Clinique {clinic} · {proposal_id}")

    if item["last_event"] == "question":
        st.warning("Les agents se sont arrêtés et vous posent une question.")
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
        continue

    numbers = payload["plan"]
    left, right = st.columns([3, 2])

    with left:
        history = db.client.query(
            f"SELECT week, value FROM {name}.clinic_weekly FINAL WHERE clinic = %(c)s AND series = %(s)s "
            "AND week >= today() - INTERVAL 52 WEEK ORDER BY week", parameters={"c": clinic, "s": series}).result_rows
        forecast = db.client.query(
            f"SELECT week, q10, q50, q90, model, made_at FROM {name}.forecasts WHERE run_id = %(r)s AND series = %(s)s "
            "ORDER BY week", parameters={"r": item["run_id"], "s": series}).result_rows
        chart = pd.DataFrame({"semaine": [row[0] for row in history], "réel": [row[1] for row in history]}).set_index("semaine")
        if forecast:
            future = pd.DataFrame({"semaine": [row[0] for row in forecast], "q10": [row[1] for row in forecast],
                                   "médiane": [row[2] for row in forecast], "q90": [row[3] for row in forecast]}).set_index("semaine")
            chart = pd.concat([chart, future])
            st.caption(f"{series} par semaine — prévision de {forecast[0][4]}, faite le {forecast[0][5]:%d/%m/%Y à %H:%M} UTC")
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
