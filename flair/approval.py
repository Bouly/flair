"""La validation humaine. Rien ne part sans elle, et même validé, tout reste en bac à sable.

Le journal `proposal_events` est en ajout seul : proposed -> approved | rejected -> sandboxed.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

HUMAN_PREFIX = "humain:"


class Refused(Exception):
    """L'action demandée n'est pas permise dans l'état actuel de la proposition."""


def _last(db, proposal_id: str) -> dict:
    events = db.events(proposal_id)
    if not events:
        raise Refused(f"proposition inconnue : {proposal_id}")
    return events[-1]


def _now():
    return datetime.now(timezone.utc)


def _score(db, run_id: str, value: float, comment: str) -> None:
    """Note la décision humaine sur la trace Langfuse de l'exécution : c'est l'évaluation par l'expert."""
    try:
        from langfuse import get_client

        trace_id = db.trace_of(run_id)
        if trace_id:
            client = get_client()
            client.create_score(trace_id=trace_id, name="decision_humaine", value=value, comment=comment[:500])
            client.flush()
    except Exception:  # noqa: BLE001 — la décision est déjà enregistrée dans ClickHouse
        pass


def approve(db, proposal_id: str, who: str) -> None:
    if not who.strip():
        raise Refused("il faut le nom de la personne qui valide")
    last = _last(db, proposal_id)
    if last["event"] != "proposed":
        raise Refused(f"seule une proposition en attente peut être validée (état actuel : {last['event']})")
    db.add_event(proposal_id, last["run_id"], _now(), "approved", HUMAN_PREFIX + who.strip(), "{}")
    _score(db, last["run_id"], 1.0, f"validée par {who.strip()}")


def reject(db, proposal_id: str, who: str, reason: str) -> None:
    if not who.strip():
        raise Refused("il faut le nom de la personne qui écarte")
    if not reason.strip():
        raise Refused("le motif est obligatoire pour écarter une proposition")
    last = _last(db, proposal_id)
    if last["event"] not in ("proposed", "question"):
        raise Refused(f"cette proposition n'est plus en attente (état actuel : {last['event']})")
    db.add_event(proposal_id, last["run_id"], _now(), "rejected", HUMAN_PREFIX + who.strip(),
                 json.dumps({"motif": reason.strip()}, ensure_ascii=False))
    _score(db, last["run_id"], 0.0, f"écartée par {who.strip()} : {reason.strip()}")


def send_to_sandbox(db, proposal_id: str) -> list[dict]:
    """Prépare les messages d'une proposition VALIDÉE PAR UN HUMAIN. Aucun message n'est réellement envoyé."""
    events = db.events(proposal_id)
    if not events:
        raise Refused(f"proposition inconnue : {proposal_id}")
    last = events[-1]
    if last["event"] != "approved" or not str(last["actor"]).startswith(HUMAN_PREFIX):
        raise Refused("pas de validation humaine enregistrée : rien ne part")
    payload = json.loads(events[0]["payload"])
    messages = [{"chat": cat["cat_key"], "message": payload.get("message_proprietaire", ""), "etat": "bac à sable"}
                for cat in payload.get("chats_a_rappeler_d_abord", [])]
    db.add_event(proposal_id, last["run_id"], _now(), "sandboxed", "flair",
                 json.dumps({"messages": len(messages), "envoi_reel": False}, ensure_ascii=False))
    return messages
