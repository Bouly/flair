"""Prévision avec Timestral, en local sur CPU.

Les séries n'ont pas la même longueur : elles sont complétées à gauche par des NaN, que
Timestral lit comme des valeurs manquantes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

DEFAULT_MODEL = "mistralai/Timestral-28M"


def _to_numpy(x) -> np.ndarray:
    if hasattr(x, "detach"):
        x = x.detach().cpu().numpy()
    return np.asarray(x, dtype=float)


@dataclass(frozen=True)
class Forecast:
    quantiles: np.ndarray        # (séries, horizon, niveaux)
    levels: tuple[float, ...]
    model: str
    made_at: datetime

    def q(self, level: float) -> np.ndarray:
        """Le quantile `level` : tableau (séries, horizon)."""
        index = int(np.argmin(np.abs(np.array(self.levels) - level)))
        if abs(self.levels[index] - level) > 1e-6:
            raise ValueError(f"quantile {level} absent, niveaux disponibles : {self.levels}")
        return self.quantiles[:, :, index]

    @property
    def median(self) -> np.ndarray:
        return self.q(0.5)


class Forecaster:
    def __init__(self, model: str | None = None, device: str = "cpu"):
        from timestral import TimestralForecaster

        self.model = model or os.environ.get("TIMESTRAL_MODEL") or DEFAULT_MODEL
        self._forecaster = TimestralForecaster.from_pretrained(self.model, device=device)

    def forecast(self, series: list[np.ndarray], horizon: int = 12) -> Forecast:
        """Prévoit `horizon` pas pour chaque série (une variable par série)."""
        length = max(len(s) for s in series)
        context = np.full((len(series), length), np.nan)
        for row, s in enumerate(series):
            context[row, length - len(s):] = s
        result = self._forecaster.forecast(context, prediction_length=horizon)
        quantiles = _to_numpy(result.quantiles)
        if quantiles.ndim == 4:                      # (séries, variables, horizon, niveaux)
            quantiles = quantiles[:, 0]
        levels = tuple(float(level) for level in result.quantile_levels)
        return Forecast(quantiles, levels, self.model, datetime.now(timezone.utc))
