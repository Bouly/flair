"""La liste des chats à risque d'une clinique, classée (chats SIMULÉS).

Les signaux sont ceux que Treats a mesurés sur de vraies cliniques ; les chats, eux, sortent de
synth.py. Chaque signal donne un fait lisible, comme dans le moteur de Treats.
"""

from __future__ import annotations

from dataclasses import dataclass, field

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
    weight_months_ago: list = field(default_factory=list)   # les pesées : il y a combien de mois…
    weights_kg: list = field(default_factory=list)          # … et le poids ce jour-là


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
    fact = f"A perdu {fr(-change, 0)} % de son poids en un an ({fr(reference.max())} kg → {fr(recent[-1])} kg)"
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
            facts.append(f"Prise de sang : reins fatigués (créatinine {fr(value, 0)} mg/L) il y a {int(rng.uniform(2, 14))} mois, jamais refaite")
        if rng.random() < (0.20 if sick else 0.03):
            signals.append("DENSITE_BASSE_CREAT_NORMALE")
            facts.append(f"Urine trop diluée, premier signe de reins fatigués (densité 1,0{int(rng.uniform(18, 34))})")
        if not signals:
            continue
        age = (TODAY - cat.birth) / 12.0
        score = sum(POINTS[s] for s in signals) + (min(-change, 30.0) / 10.0 if fired else 0.0)
        facts.insert(0, f"{fr(age, 0)} ans")
        out.append(AtRisk(clinic, cat.key, round(age, 1), round(score, 2), signals, facts,
                          float(cat.weights[-1]), round(change, 1), sick,
                          [int(TODAY - m) for m in cat.months], [round(float(w), 2) for w in cat.weights]))
    return sorted(out, key=lambda c: (c.clinic, -c.score))


# Chien senior : les signaux qui précèdent un diabète ou une maladie de Cushing dans les études de Treats
# (soif excessive notée 7 fois plus souvent avant un diabète, appétit augmenté 11 fois plus avant un Cushing).
DOG_POINTS = {"SOIF_SANS_BILAN": 3.0, "GLYCEMIE_SANS_CONTROLE": 3.0, "APPETIT_AUGMENTE": 2.0}


def _dog_weights(rng: np.random.Generator, last: float, signals: list[str]) -> tuple[list[int], list[float]]:
    """Les pesées SIMULÉES d'un chien sur trois ans, qui finissent à son poids d'aujourd'hui.

    Un diabète non équilibré fait maigrir ; une maladie de Cushing fait prendre du poids. Sinon, le poids est stable.
    """
    drift = 0.0                                   # variation sur les 18 derniers mois, en part du poids
    if "GLYCEMIE_SANS_CONTROLE" in signals:
        drift -= float(rng.uniform(0.06, 0.14))
    if "APPETIT_AUGMENTE" in signals:
        drift += float(rng.uniform(0.05, 0.12))
    months_ago = sorted({0, *(int(m) for m in rng.integers(2, 37, size=int(rng.integers(5, 9))))}, reverse=True)
    weights = []
    for m in months_ago:
        before = min(m, 18) / 18.0                # la dérive se fait sur les 18 derniers mois
        noise = 0.0 if m == 0 else float(rng.normal(0, 0.012))
        weights.append(round(last / (1.0 + drift) * (1.0 + drift * (1.0 - before)) * (1.0 + noise), 2))
    return months_ago, weights


def dogs_at_risk(seed: int = 20261206) -> list[AtRisk]:
    """Les chiens seniors SIMULÉS qui portent au moins un signal aujourd'hui, toutes cliniques confondues."""
    rng = np.random.default_rng(seed)
    weigh = np.random.default_rng(seed + 1)      # un tirage à part : les pesées ne changent ni la liste ni les scores
    out, index = [], 0
    for clinic, size in CLINICS.items():
        for _ in range(int(round(34 * size))):
            index += 1
            signals, facts = [], []
            if rng.random() < 0.75:
                signals.append("SOIF_SANS_BILAN")
                facts.append(f"Boit beaucoup plus qu'avant, noté il y a {int(rng.uniform(1, 9))} mois, aucune prise de sang depuis")
            if rng.random() < 0.30:
                signals.append("GLYCEMIE_SANS_CONTROLE")
                facts.append(f"Trop de sucre dans le sang (glycémie {fr(rng.uniform(1.4, 2.3))} g/L) il y a {int(rng.uniform(2, 12))} mois, jamais recontrôlé")
            if rng.random() < 0.40 or not signals:
                signals.append("APPETIT_AUGMENTE")
                facts.append("Mange beaucoup plus qu'avant, noté en consultation")
            age = float(rng.uniform(8, 15))
            facts.insert(0, f"{fr(age, 0)} ans")
            score = sum(DOG_POINTS[s] for s in signals) + float(rng.uniform(0, 0.9))
            last = round(float(rng.uniform(7, 38)), 1)
            months_ago, weights = _dog_weights(weigh, last, signals)
            out.append(AtRisk(clinic, f"sim-chien-{index:04d}", round(age, 1), round(score, 2), signals, facts,
                              last, 0.0, False, months_ago, weights))
    return sorted(out, key=lambda d: (d.clinic, -d.score))
