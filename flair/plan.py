"""Du chiffre à la décision : combien de créneaux restent, combien de propriétaires rappeler.

Fonctions pures. Les nombres viennent de Timestral et de ce calcul, jamais du modèle de langage.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

ORDER = {"ok": 0, "prudence": 1, "demander_humain": 2}
Z90 = 1.2815515655446004      # quantile 90 % de la loi normale
TOTAL_RHO = 0.05              # dépendance entre semaines, réglée par flair.calibrate (results/calibration.json)


def total_interval(q10, q50, q90, rho: float = TOTAL_RHO) -> tuple[float, float, float]:
    """Fourchette q10-q90 du TOTAL sur l'horizon, à partir des fourchettes de chaque semaine.

    Les semaines ne se trompent pas toutes dans le même sens : additionner les q90 exagère. On additionne
    les variances, avec une dépendance `rho` entre semaines (0 = indépendantes, 1 = somme des bornes).
    """
    spreads = [(high - low) / (2 * Z90) for low, high in zip(q10, q90)]
    variance = (1 - rho) * sum(s * s for s in spreads) + rho * sum(spreads) ** 2
    total = float(sum(q50))
    spread = Z90 * math.sqrt(variance)
    return max(0.0, total - spread), total, total + spread


@dataclass(frozen=True)
class CapacityPlan:
    horizon_weeks: int
    slots_total: int            # créneaux de bilan sur l'horizon
    demand_q10: float           # demande spontanée prévue sur l'horizon (voir total_interval)
    demand_q50: float
    demand_q90: float
    free_at_median: int         # créneaux libres si la demande suit la médiane
    free_at_q90: int            # créneaux libres même si la demande monte au q90
    response_rate: float        # HYPOTHÈSE : part des propriétaires rappelés qui prennent rendez-vous
    recall_safe: int            # propriétaires à rappeler sans risque de saturer
    recall_at_median: int       # propriétaires à rappeler si on parie sur la médiane

    def as_dict(self) -> dict:
        return asdict(self)


def capacity_plan(q10, q50, q90, slots_per_week: float, response_rate: float = 0.4,
                  total: tuple[float, float, float] | None = None) -> CapacityPlan:
    """Le plan « sûr » garde les créneaux libres même si la demande totale atteint son q90.

    `total` = (q10, médiane, q90) du total déjà recalé sur les erreurs passées ; sinon la fourchette
    est reconstruite à partir des semaines.
    """
    horizon = len(q50)
    slots = int(round(slots_per_week * horizon))
    d10, d50, d90 = total if total is not None else total_interval(q10, q50, q90)
    free_median = max(0, math.floor(slots - d50))
    free_q90 = max(0, math.floor(slots - d90))
    return CapacityPlan(horizon, slots, round(d10, 1), round(d50, 1), round(d90, 1), free_median, free_q90,
                        response_rate, math.floor(free_q90 / response_rate), math.floor(free_median / response_rate))


def worst(*verdicts: str) -> str:
    return max(verdicts, key=lambda verdict: ORDER.get(verdict, 2))


def flags(*, q10, q50, q90, recent_mean: float, days_since_last_week: int, backtest: dict | None,
          slots_per_week: float | None, total: tuple[float, float, float] | None = None) -> list[dict]:
    """Contrôles chiffrés de la prévision, avant que quiconque agisse. Chaque drapeau porte sa gravité."""
    out = []
    low, total, high = total if total is not None else total_interval(q10, q50, q90)
    if days_since_last_week > 21:
        out.append({"code": "donnees_perimees", "gravite": "demander_humain",
                    "fait": f"dernière semaine connue il y a {days_since_last_week} jours"})
    if total > 0 and (high - low) / total > 0.6:
        out.append({"code": "intervalle_large", "gravite": "prudence",
                    "fait": f"l'écart q10-q90 du total vaut {100 * (high - low) / total:.0f} % de la médiane"})
    if total / max(len(q50), 1) < 5:
        out.append({"code": "petits_nombres", "gravite": "prudence",
                    "fait": f"moins de 5 par semaine en moyenne ({total / max(len(q50), 1):.1f}) : le hasard pèse lourd"})
    if recent_mean > 0 and abs(q50[0] - recent_mean) / recent_mean > 0.4:
        out.append({"code": "rupture", "gravite": "prudence",
                    "fait": f"la première semaine prévue ({q50[0]:.1f}) s'écarte de plus de 40 % des 8 dernières ({recent_mean:.1f})"})
    if backtest is None:
        out.append({"code": "backtest_absent", "gravite": "prudence", "fait": "aucun backtest enregistré pour cette série"})
    elif backtest.get("vs_saisonniere", 0) > 1.0:
        out.append({"code": "backtest_mauvais", "gravite": "demander_humain",
                    "fait": f"au backtest, Timestral fait moins bien que « l'an dernier » sur cette série ({backtest['vs_saisonniere']:.2f})"})
    if slots_per_week is not None and total > slots_per_week * len(q50):
        out.append({"code": "capacite_depassee", "gravite": "demander_humain",
                    "fait": f"la clinique devrait déjà faire {total:.0f} bilans de santé, plus que les {slots_per_week * len(q50):.0f} qu'elle peut faire"})
    return out
