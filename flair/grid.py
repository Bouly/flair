"""Mise en grille mensuelle des mesures d'un animal.

Partout dans Flair, le temps est un numéro de mois entier (mois écoulés depuis janvier 1970).
Un mois sans mesure vaut NaN : Timestral lit NaN comme « valeur manquante ».
"""

from __future__ import annotations

import numpy as np


def to_month(date) -> int:
    """Numéro de mois d'une date (chaîne ISO, date ou datetime64)."""
    return int(np.datetime64(date, "M").astype(int))


def from_month(month: int) -> str:
    """Numéro de mois vers « AAAA-MM »."""
    return str(np.datetime64(int(month), "M"))


def monthly_grid(months, values, start: int, end: int) -> np.ndarray:
    """Moyenne par mois de `start` à `end` inclus ; NaN là où il n'y a aucune mesure."""
    size = end - start + 1
    if size <= 0:
        return np.empty(0)
    sums = np.zeros(size)
    counts = np.zeros(size)
    for month, value in zip(months, values):
        if start <= month <= end and not np.isnan(value):
            sums[month - start] += value
            counts[month - start] += 1
    grid = np.full(size, np.nan)
    seen = counts > 0
    grid[seen] = sums[seen] / counts[seen]
    return grid


def interpolate(grid: np.ndarray) -> np.ndarray:
    """Comble les trous par une droite entre deux mesures ; la dernière mesure est prolongée.

    Les NaN d'avant la première mesure sont gardés : on n'invente pas de passé.
    """
    out = grid.astype(float).copy()
    known = np.flatnonzero(~np.isnan(out))
    if known.size == 0:
        return out
    first, last = known[0], known[-1]
    inside = np.arange(first, last + 1)
    out[inside] = np.interp(inside, known, out[known])
    out[last:] = out[last]
    return out
