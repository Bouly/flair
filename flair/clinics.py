"""Activité hebdomadaire SIMULÉE de cliniques vétérinaires.

Ce ne sont pas des chiffres de vraies cliniques. Chaque série est un comptage par semaine
(consultations, bilans, diagnostics par famille) avec une saison, une tendance, les creux des
vacances et du bruit. Le format est celui qu'aurait un export d'agrégats réels : une ligne par
clinique, série et semaine, sans aucun dossier individuel.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FIRST_WEEK = np.datetime64("2021-01-04")   # un lundi
LAST_WEEK = np.datetime64("2026-11-23")    # dernière semaine complète avant le 5 décembre 2026

# Clinique -> taille relative.
CLINICS = {"A": 1.0, "B": 1.6, "C": 0.7, "D": 1.2, "E": 0.9, "F": 2.1, "G": 0.5, "H": 1.4}


@dataclass(frozen=True)
class SeriesSpec:
    name: str
    base: float          # moyenne par semaine pour une clinique de taille 1
    amplitude: float     # poids de la saison (0 = plate)
    peak_week: int       # semaine de l'année où la série culmine
    growth: float        # croissance par an
    planned: bool        # activité programmée : baisse en août et à Noël


SERIES = [
    SeriesSpec("consultations_chat_junior", 20, 0.20, 22, 0.02, True),
    SeriesSpec("consultations_chat_adulte", 45, 0.08, 18, 0.03, True),
    SeriesSpec("consultations_chat_senior", 30, 0.06, 45, 0.05, True),
    SeriesSpec("consultations_chien_junior", 18, 0.12, 24, 0.01, True),
    SeriesSpec("consultations_chien_adulte", 50, 0.10, 20, 0.02, True),
    SeriesSpec("consultations_chien_senior", 28, 0.06, 46, 0.04, True),
    SeriesSpec("vaccinations_chat", 25, 0.25, 14, 0.02, True),
    SeriesSpec("vaccinations_chien", 30, 0.25, 15, 0.01, True),
    SeriesSpec("bilans_seniors_chat", 6, 0.15, 44, 0.08, True),
    SeriesSpec("bilans_seniors_chien", 5, 0.15, 44, 0.06, True),
    SeriesSpec("analyses_sanguines", 35, 0.08, 45, 0.05, True),
    SeriesSpec("chirurgies", 16, 0.10, 10, 0.02, True),
    SeriesSpec("diagnostics_renaux_chat", 2.2, 0.12, 3, 0.04, False),
    SeriesSpec("diagnostics_renaux_chien", 0.8, 0.10, 3, 0.03, False),
    SeriesSpec("diagnostics_endocriniens_chat", 1.5, 0.08, 10, 0.04, False),
    SeriesSpec("diagnostics_urinaires_chat", 3.0, 0.20, 2, 0.02, False),
    SeriesSpec("diagnostics_digestifs", 14, 0.18, 27, 0.02, False),
    SeriesSpec("diagnostics_dermatologiques", 11, 0.35, 26, 0.02, False),
    SeriesSpec("diagnostics_parasitaires", 6, 0.60, 22, 0.01, False),
    SeriesSpec("epillets_chien", 2.5, 1.00, 23, 0.00, False),
    SeriesSpec("traumatologie", 7, 0.30, 28, 0.01, False),
    SeriesSpec("hospitalisations", 9, 0.10, 2, 0.03, False),
    SeriesSpec("urgences", 12, 0.15, 30, 0.03, False),
    SeriesSpec("euthanasies", 2.5, 0.15, 1, 0.01, False),
]


def weeks() -> np.ndarray:
    """Les lundis de la période, du premier au dernier inclus."""
    return np.arange(FIRST_WEEK, LAST_WEEK + np.timedelta64(1, "D"), np.timedelta64(7, "D"))


def _week_of_year(week: np.ndarray) -> np.ndarray:
    start_of_year = week.astype("datetime64[Y]").astype("datetime64[D]")
    return (week - start_of_year).astype(int) // 7 + 1


def _season(spec: SeriesSpec, week_of_year: np.ndarray) -> np.ndarray:
    angle = 2 * np.pi * (week_of_year - spec.peak_week) / 52.18
    if spec.amplitude >= 1.0:                       # série presque nulle hors saison (épillets)
        return 0.03 + 3.5 * np.exp(4.0 * (np.cos(angle) - 1.0))
    return 1.0 + spec.amplitude * np.cos(angle)


def _holidays(spec: SeriesSpec, week_of_year: np.ndarray) -> np.ndarray:
    factor = np.ones(week_of_year.size)
    august = (week_of_year >= 31) & (week_of_year <= 34)
    year_end = (week_of_year >= 52) | (week_of_year == 1)
    factor[august] = 0.80 if spec.planned else 1.08
    factor[year_end] = 0.75 if spec.planned else 1.05
    return factor


def simulate(seed: int = 20261205) -> list[tuple[str, str, str, float]]:
    """Rend les lignes (clinique, série, semaine « AAAA-MM-JJ », valeur)."""
    rng = np.random.default_rng(seed)
    week = weeks()
    week_of_year = _week_of_year(week)
    years = (week - FIRST_WEEK).astype(int) / 365.25
    labels = week.astype(str)
    rows = []
    for clinic, size in CLINICS.items():
        for spec in SERIES:
            local = rng.lognormal(0.0, 0.15)                      # chaque clinique a son profil
            rate = spec.base * size * local * (1 + spec.growth) ** years
            rate = rate * _season(spec, week_of_year) * _holidays(spec, week_of_year)
            rate = rate * rng.gamma(30.0, 1 / 30.0, week.size)    # semaines plus ou moins chargées
            counts = rng.poisson(rate)
            rows.extend((clinic, spec.name, label, float(count)) for label, count in zip(labels, counts))
    return rows


CAPACITY_SERIES = ("bilans_seniors_chat", "bilans_seniors_chien")


def capacity(rows: list[tuple[str, str, str, float]]) -> list[tuple[str, str, float]]:
    """Créneaux de bilan par semaine : 30 % au-dessus de la moyenne des 26 dernières semaines (simulé)."""
    recent: dict[tuple[str, str], list[float]] = {}
    for clinic, series, _, value in rows:
        if series in CAPACITY_SERIES:
            recent.setdefault((clinic, series), []).append(value)
    return [(clinic, series, float(np.ceil(1.3 * np.mean(values[-26:])))) for (clinic, series), values in recent.items()]
