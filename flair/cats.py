"""La liste des chats à risque d'une clinique, classée (chats SIMULÉS).

Les signaux sont ceux que Treats a mesurés sur de vraies cliniques ; les chats, eux, sortent de
synth.py. Chaque signal donne un fait lisible, comme dans le moteur de Treats.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from flair import baselines
from flair.clinics import CLINICS
from flair.synth import Cat, simulate

TODAY = 683            # décembre 2026, en mois depuis janvier 1970
AS_OF = "2026-12-05"

# Signal -> points. La valeur rénale anormale est le signal le plus fort (étude IRC, 73 %).
POINTS = {"VALEUR_RENALE_SANS_SUIVI": 3.0, "CHAT_SENIOR_AMAIGRI": 2.0, "DENSITE_BASSE_CREAT_NORMALE": 2.0}


@dataclass(frozen=True)
class AtRisk:
    clinic: str
    cat_key: str
    age_years: float
    score: float
    signals: list[str]
    facts: list[str]
    last_weight_kg: float
    weight_change_pct: float
    future_case: bool          # vérité de la simulation ; n'est jamais montrée aux agents


def fr(value: float, digits: int = 1) -> str:
    """Nombre à la française : 4.2 -> « 4,2 »."""
    return f"{value:.{digits}f}".replace(".", ",")


def _as_of_today(cat: Cat, rng: np.random.Generator) -> Cat:
    """Décale le suivi pour que le chat soit vu aujourd'hui, avant tout diagnostic."""
    if cat.is_case:
        lead = int(rng.uniform(3, 24))                 # le diagnostic tombera dans 3 à 24 mois
        shift = TODAY + lead - cat.diagnosis
    else:
        shift = TODAY - int(rng.uniform(0, 10)) - int(cat.months[-1])
    months = cat.months + shift
    seen = months <= TODAY
    return Cat(cat.key, cat.birth + shift, months[seen], cat.weights[seen], cat.diagnosis)


def _weight_fact(cat: Cat) -> tuple[bool, float, str]:
    recent = cat.weights[cat.months > TODAY - 12]
    reference = cat.weights[(cat.months > TODAY - 36) & (cat.months <= TODAY - 12)]
    if recent.size == 0 or reference.size == 0:
        return False, 0.0, ""
    change = 100.0 * (recent[-1] / reference.max() - 1.0)
    fact = f"Poids {fr(change, 0)} % en un an ({fr(reference.max())} kg → {fr(recent[-1])} kg)"
    return baselines.treats_rule(cat.months, cat.weights, TODAY, cat.birth), change, fact


def at_risk(n_cases: int = 260, n_controls: int = 2600, seed: int = 20261205) -> list[AtRisk]:
    """Les chats qui portent au moins un signal aujourd'hui, toutes cliniques confondues."""
    rng = np.random.default_rng(seed)
    clinics = list(CLINICS)
    weights = np.array(list(CLINICS.values()))
    out = []
    for cat in simulate(n_cases, n_controls, seed):
        cat = _as_of_today(cat, rng)
        if cat.months.size < 2:
            continue
        clinic = str(rng.choice(clinics, p=weights / weights.sum()))
        sick = cat.is_case
        signals, facts = [], []
        fired, change, fact = _weight_fact(cat)
        if fired:
            signals.append("CHAT_SENIOR_AMAIGRI")
            facts.append(fact)
        if rng.random() < (0.30 if sick else 0.02):
            value = rng.uniform(19, 26)
            signals.append("VALEUR_RENALE_SANS_SUIVI")
            facts.append(f"Créatinine {fr(value, 0)} mg/L il y a {int(rng.uniform(2, 14))} mois, jamais recontrôlée")
        if rng.random() < (0.20 if sick else 0.03):
            signals.append("DENSITE_BASSE_CREAT_NORMALE")
            facts.append(f"Densité urinaire 1,0{int(rng.uniform(18, 34))} avec une créatinine normale")
        if not signals:
            continue
        age = (TODAY - cat.birth) / 12.0
        score = sum(POINTS[s] for s in signals) + (min(-change, 30.0) / 10.0 if fired else 0.0)
        facts.insert(0, f"{fr(age, 0)} ans")
        out.append(AtRisk(clinic, cat.key, round(age, 1), round(score, 2), signals, facts,
                          float(cat.weights[-1]), round(change, 1), sick))
    return sorted(out, key=lambda c: (c.clinic, -c.score))
