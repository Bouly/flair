"""Timestral recalé sur ses propres erreurs passées, série par série.

Tous les nombres viennent de Timestral. On rejoue le modèle sur les fenêtres déjà écoulées, on
regarde de combien il s'est trompé sur le total, et on corrige la prévision du jour avec ça.
Rien de ce qui est daté après l'origine n'est lu. Méthode et constantes fixées dans PREREG.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from flair import plan

WINDOWS = 19          # fenêtres passées rejouées, sans chevauchement
RECENT = 6            # fenêtres les plus récentes, pour le biais
BIAS_MIN, BIAS_MAX = 0.7, 1.4
UPPER_RANK, LOWER_RANK = 18, 2   # rangs (à partir de 1) parmi les 19 rapports corrigés : 90 % et 10 %
MIN_CONTEXT = 52      # semaines d'historique exigées avant la plus ancienne fenêtre
MIN_VALID = 10        # en dessous, pas de recalage : on garde la fourchette brute


@dataclass(frozen=True)
class Totals:
    """Totaux sur l'horizon, une valeur par série."""
    raw_median: np.ndarray
    raw_q10: np.ndarray
    raw_q90: np.ndarray
    median: np.ndarray
    q10: np.ndarray
    q90: np.ndarray
    bias: np.ndarray
    recalibrated: np.ndarray     # False là où l'historique ne suffisait pas
    model: str


def correction(ratios_recent_first: np.ndarray) -> tuple[float, float, float] | None:
    """(biais, borne basse, borne haute) à partir des rapports réel ÷ prévu, du plus récent au plus ancien."""
    valid = ratios_recent_first[np.isfinite(ratios_recent_first)]
    if valid.size < MIN_VALID:
        return None
    recent = ratios_recent_first[:RECENT]
    recent = recent[np.isfinite(recent)]
    bias = float(np.clip(np.median(recent if recent.size else valid), BIAS_MIN, BIAS_MAX))
    corrected = np.sort(valid / bias)
    high = corrected[min(UPPER_RANK, corrected.size) - 1]
    low = corrected[min(LOWER_RANK, corrected.size) - 1]
    return bias, float(low), float(high)


def totals(forecaster, matrix: np.ndarray, origin: int, horizon: int = 8, raw_rho: float | None = None) -> Totals:
    """Totaux bruts et recalés pour toutes les séries de `matrix` (séries, semaines), vus à `origin`."""
    series = matrix.shape[0]
    forecast = forecaster.forecast([row[:origin] for row in matrix], horizon)
    q10w, q50w, q90w = forecast.q(0.1), forecast.q(0.5), forecast.q(0.9)
    rho = plan.TOTAL_RHO if raw_rho is None else raw_rho
    raw = np.array([plan.total_interval(q10w[i], q50w[i], q90w[i], rho=rho) for i in range(series)])
    raw_q10, raw_median, raw_q90 = raw[:, 0], raw[:, 1], raw[:, 2]

    ratios = np.full((series, WINDOWS), np.nan)
    for k in range(1, WINDOWS + 1):
        start = origin - horizon * k
        if start < MIN_CONTEXT:
            break
        past = forecaster.forecast([row[:start] for row in matrix], horizon)
        predicted = past.q(0.5).sum(axis=1)
        actual = matrix[:, start:start + horizon].sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratios[:, k - 1] = np.where(predicted > 0, actual / predicted, np.nan)

    median, q10, q90 = raw_median.copy(), raw_q10.copy(), raw_q90.copy()
    bias = np.ones(series)
    done = np.zeros(series, dtype=bool)
    for i in range(series):
        found = correction(ratios[i])
        if found is None:
            continue
        bias[i], low, high = found
        median[i] = raw_median[i] * bias[i]
        q10[i], q90[i] = median[i] * low, median[i] * high
        done[i] = True
    return Totals(raw_median, raw_q10, raw_q90, median, q10, q90, bias, done, forecast.model)


def total(forecaster, values, horizon: int = 8) -> dict:
    """Pour une seule série, à la date d'aujourd'hui : ce dont un agent a besoin."""
    found = totals(forecaster, np.asarray([values], dtype=float), len(values), horizon)
    return {"q10": float(found.q10[0]), "q50": float(found.median[0]), "q90": float(found.q90[0]),
            "biais": float(found.bias[0]), "recale": bool(found.recalibrated[0]),
            "brut": {"q10": float(found.raw_q10[0]), "q50": float(found.raw_median[0]), "q90": float(found.raw_q90[0])}}
