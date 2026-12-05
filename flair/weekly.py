"""Les séries hebdomadaires des cliniques, lues dans ClickHouse (ou simulées si aucun n'est configuré)."""

from __future__ import annotations

import os

import numpy as np
from dotenv import load_dotenv

from flair import clinics, store

Key = tuple[str, str]          # (clinique, série)

SERIES_SQL = """
SELECT clinic, series, groupArray(week) AS weeks, groupArray(value) AS vals
FROM (SELECT clinic, series, week, value FROM {db}.clinic_weekly FINAL WHERE source = %(source)s ORDER BY clinic, series, week)
GROUP BY clinic, series
ORDER BY clinic, series
"""


def has_clickhouse() -> bool:
    load_dotenv()
    return bool(os.environ.get("CLICKHOUSE_HOST"))


def _on_grid(grid: np.ndarray, weeks, values) -> np.ndarray:
    """Place une série sur la grille commune ; une semaine absente vaut NaN."""
    out = np.full(grid.size, np.nan)
    index = {str(week): i for i, week in enumerate(grid)}
    for week, value in zip(weeks, values):
        position = index.get(str(week)[:10])
        if position is not None:
            out[position] = value
    return out


def load_series(client=None, source: str = "simulation") -> tuple[np.ndarray, dict[Key, np.ndarray], str]:
    """Rend (semaines, {(clinique, série): valeurs}, origine des données)."""
    grid = clinics.weeks()
    if client is None and not has_clickhouse():
        if source != "simulation":
            raise SystemExit("Les séries réelles ne se lisent que dans ClickHouse.")
        series: dict[Key, list] = {}
        for clinic, name, week, value in clinics.simulate():
            series.setdefault((clinic, name), []).append(value)
        return grid, {key: np.array(values) for key, values in series.items()}, "simulation en mémoire"
    client = client or store.connect()
    rows = client.query(SERIES_SQL.format(db=store.database()), parameters={"source": source}).result_rows
    weeks = sorted({str(week)[:10] for _, _, row_weeks, _ in rows for week in row_weeks})
    grid = np.array(weeks, dtype="datetime64[D]")
    label = "ClickHouse, séries simulées" if source == "simulation" else f"ClickHouse, séries RÉELLES (cliniques anonymes, source {source})"
    return grid, {(clinic, name): _on_grid(grid, w, v) for clinic, name, w, v in rows}, label
