"""Chats SIMULÉS, pour essayer la chaîne avant d'avoir les vraies données.

Ce ne sont pas des dossiers de clinique. La forme des courbes reprend les moyennes publiées
dans l'étude IRC de Treats (poids à 95 % de la référence 21 mois avant le diagnostic, 89 % à
12 mois, 82 % à 6 mois, 79 % au diagnostic). Un résultat obtenu ici ne prouve rien sur de
vrais chats : il prouve que le code tourne.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Mois avant le diagnostic -> poids en fraction de la référence (étude IRC, chats de 10 ans et plus).
_MONTHS_BEFORE = np.array([0.0, 6.0, 12.0, 21.0, 24.0])
_RATIO = np.array([0.79, 0.82, 0.89, 0.95, 1.00])


@dataclass(frozen=True)
class Cat:
    key: str
    birth: int               # numéro de mois de naissance
    months: np.ndarray       # mois des pesées, croissants
    weights: np.ndarray      # kg
    diagnosis: int | None    # mois du diagnostic d'IRC, None pour un témoin

    @property
    def is_case(self) -> bool:
        return self.diagnosis is not None


def _visits(rng: np.random.Generator, start: int, end: int) -> np.ndarray:
    """Pesées irrégulières : un écart moyen d'environ cinq mois, jamais deux le même mois."""
    months = []
    month = start
    while month <= end:
        months.append(month)
        month += 1 + int(rng.exponential(4.0))
    return np.array(months)


def _cat(rng: np.random.Generator, index: int, case: bool, today: int) -> Cat:
    base = float(np.clip(rng.normal(4.6, 0.9), 2.8, 8.0))
    last_age = int(np.clip(rng.normal(13.2, 2.0), 10.5, 18.0) * 12) if case else int(rng.uniform(11, 17) * 12)
    end = today - int(rng.uniform(0, 36))
    birth = end - last_age
    start = birth + int(rng.uniform(5, 8) * 12)
    months = _visits(rng, start, end)

    years = (months - start) / 12.0
    ratio = 1.0 + rng.normal(-0.004, 0.01) * years            # dérive lente d'un chat qui va bien
    if case:
        severity = rng.lognormal(0.0, 0.5)                    # tous les malades ne maigrissent pas autant
        loss = 1.0 - np.interp(end - months, _MONTHS_BEFORE, _RATIO)
        ratio = np.clip(ratio - severity * loss, 0.5, None)
    weights = base * ratio * (1.0 + rng.normal(0.0, 0.025, months.size))  # bruit de balance
    return Cat(f"sim-{index:04d}", birth, months, np.round(weights, 2), end if case else None)


def simulate(n_cases: int = 150, n_controls: int = 150, seed: int = 20261205, today: int = 683) -> list[Cat]:
    """`today` = décembre 2026 par défaut (683 mois après janvier 1970)."""
    rng = np.random.default_rng(seed)
    cats = [_cat(rng, i, True, today) for i in range(n_cases)]
    cats += [_cat(rng, n_cases + i, False, today) for i in range(n_controls)]
    return cats
