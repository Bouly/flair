"""Une exécution complète : question -> plan -> prévision -> critique -> proposition en attente.

    uv run python -m flair.run --clinic B
    uv run python -m flair.run --clinic B "Combien de bilans seniors prévoir en janvier ?"
"""

from __future__ import annotations

import argparse
import json

from langfuse import get_client

from flair.agents import Run, orchestrate
from flair.forecast import Forecaster
from flair.llm import MistralLLM
from flair.store import Db

QUESTION = ("Sur les 8 prochaines semaines, combien de créneaux de bilan senior chat restera-t-il, et combien de "
            "propriétaires de chats à risque rénal faut-il rappeler ?")

QUESTIONS = {
    "chat": QUESTION,
    "chien": ("Sur les 8 prochaines semaines, combien de créneaux de bilan senior chien restera-t-il, et combien de "
              "propriétaires de chiens à risque de diabète ou de Cushing faut-il rappeler ?"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Flair : prévoir, puis proposer.")
    parser.add_argument("question", nargs="?", default=QUESTION)
    parser.add_argument("--clinic", default="E")
    parser.add_argument("--species", default="chat", choices=["chat", "chien"])
    args = parser.parse_args()

    question = QUESTIONS[args.species] if args.question == QUESTION else args.question
    run = Run(db=Db(), llm=MistralLLM(), forecaster=Forecaster(), clinic=args.clinic, question=question, species=args.species)
    summary = orchestrate(run)
    get_client().flush()

    for step in run.steps:
        if step["kind"] in ("plan", "decision"):
            print(f"\n=== {step['agent']} · {step['kind']} ===\n{step['content']}")
        elif step["kind"] != "bilan":
            content = step["content"]
            short = {key: content[key] for key in ("sql", "prevision_id", "verdict", "raisons", "recommandation", "erreur",
                                                   "question_au_veterinaire", "proposition_id") if key in content}
            print(f"\n=== {step['agent']} · {step['kind']} ===\n{json.dumps(short, ensure_ascii=False, indent=2, default=str)}")
    print("\n=== bilan ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
