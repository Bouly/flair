"""Premier essai : Timestral sait-il prolonger une courbe de poids à trous ?

    uv run python -m flair.smoke

Sur des chats SIMULÉS (voir synth.py). On se place 12 mois avant la fin du suivi, on ne montre
que le passé, et on compare la prévision aux pesées réellement faites ensuite.
"""

from __future__ import annotations

import time

import numpy as np

from flair import baselines
from flair.forecast import Forecaster
from flair.grid import interpolate, monthly_grid
from flair.synth import simulate

HORIZON = 12
MIN_PAST = 4


def _cases(cats):
    """Garde les chats avec assez de passé et au moins une pesée dans l'horizon."""
    kept = []
    for cat in cats:
        origin = int(cat.months[-1]) - HORIZON
        past = cat.months <= origin
        future = ~past
        if past.sum() >= MIN_PAST and future.sum() >= 1:
            kept.append((cat, origin, future))
    return kept


def main() -> None:
    kept = _cases(simulate())
    print(f"{len(kept)} chats simulés retenus "
          f"({sum(c.is_case for c, _, _ in kept)} malades, {sum(not c.is_case for c, _, _ in kept)} témoins)")
    points = [int((c.months <= o).sum()) for c, o, _ in kept]
    spans = [o - int(c.months[0]) + 1 for c, o, _ in kept]
    print(f"passé connu : {np.median(points):.0f} pesées en médiane sur {np.median(spans):.0f} mois "
          f"({100 * np.sum(points) / np.sum(spans):.0f} % des mois ont une pesée)")

    grids = [monthly_grid(c.months, c.weights, int(c.months[0]), o) for c, o, _ in kept]
    forecaster = Forecaster()
    variants = {}
    for name, series in (("Timestral, trous = NaN", grids), ("Timestral, trous comblés", [interpolate(g) for g in grids])):
        start = time.perf_counter()
        variants[name] = forecaster.forecast(series, HORIZON)
        seconds = time.perf_counter() - start
        print(f"{name} : {seconds:.1f} s pour {len(series)} séries ({1000 * seconds / len(series):.0f} ms par chat)")
    print(f"modèle : {forecaster.model}\n")

    rows = {name: [] for name in (*variants, "dernier poids reporté", "droite de tendance")}
    inside = {name: [] for name in variants}
    for index, (cat, origin, future) in enumerate(kept):
        steps = cat.months[future] - origin - 1          # 0 = le mois qui suit l'origine
        actual = cat.weights[future]
        scale = cat.weights[~future][-1]
        group = "malade" if cat.is_case else "témoin"
        predictions = {
            "dernier poids reporté": baselines.last_value(cat.months, cat.weights, origin, HORIZON)[steps],
            "droite de tendance": baselines.linear_trend(cat.months, cat.weights, origin, HORIZON)[steps],
        }
        for name, forecast in variants.items():
            predictions[name] = forecast.median[index, steps]
            low, high = forecast.q(0.1)[index, steps], forecast.q(0.9)[index, steps]
            inside[name].extend((actual >= low) & (actual <= high))
        for name, predicted in predictions.items():
            for error in np.abs(predicted - actual) / scale:
                rows[name].append((group, error))

    print(f"Erreur absolue moyenne sur le poids, en % du dernier poids connu (horizon 1 à {HORIZON} mois)")
    print(f"{'':28}{'malades':>10}{'témoins':>10}{'tous':>10}")
    for name, errors in rows.items():
        sick = np.mean([e for g, e in errors if g == "malade"])
        well = np.mean([e for g, e in errors if g == "témoin"])
        both = np.mean([e for _, e in errors])
        print(f"{name:28}{100 * sick:>9.1f}%{100 * well:>9.1f}%{100 * both:>9.1f}%")
    print()
    for name, hits in inside.items():
        print(f"{name} : l'intervalle q10-q90 contient {100 * np.mean(hits):.0f} % des pesées (attendu : 80 %)")


if __name__ == "__main__":
    main()
