"""Un cas rejoué à l'envers : aurait-on vu venir ce chat ? (chat SIMULÉ)

    uv run python -m flair.cas

On prend un chat de la simulation dont on connaît la fin (diagnostic d'insuffisance rénale), on cache
ses 8 dernières semaines, et on rejoue la règle de signal mois après mois, en ne montrant que le passé.

Ce que ça montre : à quel moment le chat aurait été signalé, et combien de mois avant le diagnostic.
Ce que ça ne montre pas : une prévision de la date du diagnostic. Le signal par animal vient de la règle
Treats sur le poids (baselines.treats_rule), pas de Timestral, qui prévoit par clinique.

Le chat montré n'est pas choisi à la main : c'est celui dont l'avance est la médiane des chats repérés.
Les chats non repérés et les fausses alertes sont comptés dans le même fichier.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from flair import baselines
from flair.synth import Cat, simulate

HIDDEN_MONTHS = 2          # 8 semaines : le suivi est daté au mois, donc 2 mois
SEED = 20261205
N_CASES, N_CONTROLS = 260, 2600        # la même cohorte que la liste des chats à risque (cats.py)
NAME = "Kitty"
# Mesuré par Treats sur de vrais chats, avant l'événement (étude IRC citée dans PLAN.md) : la règle repère 55 % des
# futures insuffisances rénales, avec 27 % de fausses alertes. La simulation est plus facile que le réel.
REAL = {"part_reperes": 0.55, "part_fausses_alertes": 0.27, "source": "étude Treats sur de vrais chats, avant le hackathon"}
OUT = Path(__file__).resolve().parent.parent / "results" / "cas_retrospectif.json"


def first_alert(cat: Cat, until: int) -> int | None:
    """Le premier mois où la règle signale le chat, sans rien lire après `until`."""
    for asof in range(int(cat.months[0]), int(until) + 1):
        if baselines.treats_rule(cat.months, cat.weights, asof, cat.birth):
            return asof
    return None


def _end(cat: Cat) -> int:
    return int(cat.diagnosis) if cat.is_case else int(cat.months[-1])


def _loss(cat: Cat, asof: int) -> tuple[float, float]:
    """Le poids de référence et le poids récent que la règle a comparés ce mois-là."""
    seen = cat.months <= asof
    months, weights = cat.months[seen], cat.weights[seen]
    recent = weights[months > asof - 12]
    reference = weights[(months > asof - 36) & (months <= asof - 12)]
    return float(reference.max()), float(recent[-1])


def build(n_cases: int = N_CASES, n_controls: int = N_CONTROLS, seed: int = SEED) -> dict:
    cats = simulate(n_cases, n_controls, seed)
    alerts = {cat.key: first_alert(cat, _end(cat) - HIDDEN_MONTHS) for cat in cats}
    cases = [cat for cat in cats if cat.is_case]
    controls = [cat for cat in cats if not cat.is_case]
    found = sorted(((int(cat.diagnosis) - alerts[cat.key], cat.key, cat) for cat in cases if alerts[cat.key] is not None),
                   key=lambda item: (item[0], item[1]))
    false_alerts = sum(1 for cat in controls if alerts[cat.key] is not None)
    out = {
        "donnees": f"chats simulés (flair/synth.py, graine {seed}) : aucun dossier réel",
        "mois_caches": HIDDEN_MONTHS,
        "regle": "chat d'au moins 10 ans dont le dernier poids de l'année est inférieur d'au moins 10 % au poids maximal de l'année précédente",
        "choix_du_chat": "le chat malade dont l'avance est la médiane des chats repérés",
        "reel_treats": REAL,
        "cohorte": {
            "malades": len(cases), "reperes": len(found), "part_reperes": round(len(found) / len(cases), 3),
            "avance_mediane_mois": float(np.median([lead for lead, _, _ in found])) if found else None,
            "temoins": len(controls), "temoins_signales": false_alerts,
            "part_fausses_alertes": round(false_alerts / len(controls), 3),
        },
    }
    if not found:
        return out
    lead, _, cat = found[len(found) // 2]
    alert = int(cat.diagnosis) - lead
    cutoff = int(cat.diagnosis) - HIDDEN_MONTHS
    reference, recent = _loss(cat, alert)
    out["chat"] = {
        "nom": NAME, "cle": cat.key, "age_au_diagnostic_ans": round((int(cat.diagnosis) - cat.birth) / 12.0, 1),
        "alerte_mois_avant_diagnostic": lead,
        "poids_reference_kg": round(reference, 2), "poids_a_l_alerte_kg": round(recent, 2),
        "perte_pct": round(100.0 * (1.0 - recent / reference), 1),
        "pesees_cachees": int((cat.months > cutoff).sum()),
        "pesees": [{"mois_avant_diagnostic": int(cat.diagnosis - month), "poids_kg": float(weight), "cachee": bool(month > cutoff)}
                   for month, weight in zip(cat.months, cat.weights)],
    }
    return out


def main() -> None:
    result = build()
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    cohort, cat = result["cohorte"], result.get("chat")
    print(f"données   : {result['donnees']}")
    print(f"cachées   : les {result['mois_caches']} derniers mois avant le diagnostic")
    print(f"repérés   : {cohort['reperes']} malades sur {cohort['malades']} ({100 * cohort['part_reperes']:.0f} %), "
          f"avance médiane {cohort['avance_mediane_mois']} mois")
    print(f"à tort    : {cohort['temoins_signales']} témoins sur {cohort['temoins']} ({100 * cohort['part_fausses_alertes']:.0f} %)")
    if cat:
        print(f"exemple   : {cat['nom']} ({cat['cle']}), signalée {cat['alerte_mois_avant_diagnostic']} mois avant le diagnostic, "
              f"{cat['poids_reference_kg']} kg → {cat['poids_a_l_alerte_kg']} kg (−{cat['perte_pct']} %)")


if __name__ == "__main__":
    main()
