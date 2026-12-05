"""Relit une exécution déjà faite, telle qu'elle est enregistrée dans ClickHouse.

    uv run python -m flair.replay              # la dernière exécution
    uv run python -m flair.replay run-b247b25f0e

Rien n'est recalculé : tout vient de la table `agent_outputs`. Utile en démo, où une exécution
complète prend quelques minutes.
"""

from __future__ import annotations

import json
import sys

from langfuse import get_client

from flair.store import Db

RULE = "─" * 78


def _show(title: str, body: str) -> None:
    print(f"\n{RULE}\n{title}\n{RULE}\n{body}")


def main() -> None:
    db = Db()
    run_id = sys.argv[1] if len(sys.argv) > 1 else db.last_run()
    if not run_id:
        raise SystemExit("Aucune exécution enregistrée. Lancez : uv run python -m flair.run --clinic B")
    steps = db.outputs(run_id)
    if not steps:
        raise SystemExit(f"Exécution inconnue : {run_id}")
    print(f"Exécution {run_id} — {steps[0]['at']:%d/%m/%Y %H:%M} UTC — {len(steps)} sorties d'agents lues dans ClickHouse")
    for step in steps:
        agent, kind = step["agent"], step["kind"]
        try:
            content = json.loads(step["content"])
        except ValueError:
            content = step["content"]
        if kind in ("plan", "decision"):
            _show(f"{agent} · {kind}", content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
        elif kind == "lecture":
            _show("agent_donnees · la requête SQL", f"{content['sql']}\n\n→ {content['nombre_de_lignes']} lignes")
        elif kind == "prevision":
            lines = [f"Timestral : {content['modele']}, faite le {content['faite_le']}, horizon {content['horizon_semaines']} semaines"]
            for name, series in content["series"].items():
                total = series["total"]
                lines.append(f"  {name:28} q10 {total['q10']:>6}   médiane {total['q50']:>6}   q90 {total['q90']:>6}"
                             f"   (même période l'an dernier : {series['meme_periode_an_dernier']})")
            first = next(iter(content["series"].values()))
            lines.append(f"\nSQL de l'historique :\n{first['sql']}")
            _show(f"agent_prevision · {content['prevision_id']}", "\n".join(lines))
        elif kind == "critique":
            lines = [f"verdict : {content['verdict']}"] + [f"  - {reason}" for reason in content["raisons"]]
            lines += [f"  contrôle : {check['fait']}" for check in content["controles"]]
            if content.get("question"):
                lines.append(f"question au vétérinaire : {content['question']}")
            _show("agent_critique", "\n".join(lines))
        elif kind == "proposition":
            numbers = content["plan"]
            _show(f"agent_redacteur · {content['proposition_id']} (en attente de validation)",
                  f"{content['recommandation']}\n{content['compromis']}\n\n"
                  f"créneaux {numbers['slots_total']} · demande {numbers['demand_q10']} / {numbers['demand_q50']} / {numbers['demand_q90']}"
                  f" · à rappeler : {numbers['recall_safe']} (sûr) à {numbers['recall_at_median']} (médiane)\n"
                  f"hypothèse : {content['hypothese']}")
        elif kind == "question":
            _show(f"agent_redacteur · ARRÊT ({content['proposition_id']})", f"Question au vétérinaire : {content['question_au_veterinaire']}")
        elif kind == "bilan":
            trace_id = content.get("trace_id") or step["trace_id"]
            url = content.get("trace_url") or (get_client().get_trace_url(trace_id=trace_id) if trace_id else "")
            _show("bilan", f"jetons : {content['jetons_entree']} en entrée, {content['jetons_sortie']} en sortie\n"
                           f"coût : {content['cout_usd']} $\ntrace Langfuse : {url or 'aucune'}")
        else:
            _show(f"{agent} · {kind}", json.dumps(content, ensure_ascii=False, indent=2)[:800])


if __name__ == "__main__":
    main()
