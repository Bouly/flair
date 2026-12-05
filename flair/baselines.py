"""Les références que Timestral doit battre, et la règle Treats actuelle.

Tout prend `asof` (numéro de mois) : rien de ce qui est daté après n'est lu.
"""

from __future__ import annotations

import numpy as np


def _known(months, values, asof: int):
    months = np.asarray(months)
    values = np.asarray(values, dtype=float)
    keep = (months <= asof) & ~np.isnan(values)
    return months[keep], values[keep]


def last_value(months, values, asof: int, horizon: int) -> np.ndarray:
    """Le dernier poids connu, reporté sur tout l'horizon."""
    _, known = _known(months, values, asof)
    return np.full(horizon, known[-1] if known.size else np.nan)


def linear_trend(months, values, asof: int, horizon: int, window: int = 24) -> np.ndarray:
    """Droite ajustée sur les mesures des `window` derniers mois, prolongée sur l'horizon.

    Moins de trois mesures dans la fenêtre : on retombe sur le dernier poids connu.
    """
    m, v = _known(months, values, asof)
    recent = m > asof - window
    if recent.sum() < 3:
        return last_value(months, values, asof, horizon)
    slope, intercept = np.polyfit(m[recent], v[recent], 1)
    future = asof + np.arange(1, horizon + 1)
    return slope * future + intercept


def treats_rule(months, weights, asof: int, birth: int) -> bool:
    """Règle Treats CHAT_SENIOR_AMAIGRI (v1), partie poids.

    Chat d'au moins 10 ans ; poids le plus récent des 12 derniers mois inférieur d'au moins
    10 % au poids maximal de l'année précédente (12 à 36 mois avant). Les conditions « aucun
    bilan » et « aucun diagnostic évoqué » de la règle complète demandent le dossier.
    """
    if asof - birth < 120:
        return False
    m, w = _known(months, weights, asof)
    recent = w[m > asof - 12]
    reference = w[(m > asof - 36) & (m <= asof - 12)]
    if recent.size == 0 or reference.size == 0:
        return False
    return bool(recent[-1] <= 0.9 * reference.max())
