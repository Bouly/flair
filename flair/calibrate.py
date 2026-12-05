"""Quelle fourchette donner à un TOTAL sur 8 semaines ?

Additionner les q90 de chaque semaine donne une borne bien trop haute : les semaines ne se trompent
pas toutes dans le même sens. On cherche donc, sur le backtest, le degré de dépendance `rho` entre
semaines (0 = indépendantes, 1 = somme des bornes) qui donne une fourchette q10-q90 juste à 80 %.

    uv run python -m flair.calibrate          # séries simulées
    uv run python -m flair.calibrate reel     # séries de consultations réelles

Réglé sur les 6 premières origines du backtest, vérifié sur les 6 dernières. Le calcul des totaux
est fait en SQL dans ClickHouse.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from flair import store
from flair.plan import Z90

TOTALS_SQL = """
SELECT
    origin,
    sum(actual) AS total_reel,
    sum(q50) AS total_median,
    sum(pow((q90 - q10) / (2 * {z}), 2)) AS somme_des_variances,
    sum((q90 - q10) / (2 * {z})) AS somme_des_ecarts
FROM {db}.backtests
WHERE backtest_id = (
    SELECT argMax(backtest_id, made_at) FROM {db}.backtests
    WHERE (clinic, series) IN (SELECT clinic, series FROM {db}.clinic_weekly WHERE source = '{source}'))
GROUP BY clinic, series, origin
ORDER BY origin"""


def coverage(rows, rho: float) -> float:
    hits = 0
    for _, actual, median, variances, spreads in rows:
        spread = Z90 * ((1 - rho) * variances + rho * spreads ** 2) ** 0.5
        hits += median - spread <= actual <= median + spread
    return hits / len(rows)


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else "simulation"
    client = store.connect()
    sql = TOTALS_SQL.format(db=store.database(), z=Z90, source=source).strip()
    rows = client.query(sql).result_rows
    origins = sorted({row[0] for row in rows})
    half = len(origins) // 2
    first = [row for row in rows if row[0] in origins[:half]]
    second = [row for row in rows if row[0] in origins[half:]]
    grid = [round(0.05 * step, 2) for step in range(21)]
    rho = min(grid, key=lambda value: abs(coverage(first, value) - 0.8))
    result = {
        "rho": rho,
        "regle_sur": f"{len(first)} totaux (origines {origins[0]} à {origins[half - 1]})",
        "verifie_sur": f"{len(second)} totaux (origines {origins[half]} à {origins[-1]})",
        "couverture_reglage": round(coverage(first, rho), 3),
        "couverture_verification": round(coverage(second, rho), 3),
        "couverture_si_semaines_independantes": round(coverage(second, 0.0), 3),
        "couverture_si_somme_des_bornes": round(coverage(second, 1.0), 3),
        "sql": sql,
    }
    Path("results").mkdir(exist_ok=True)
    result["source"] = source
    name = "results/calibration.json" if source == "simulation" else f"results/calibration_{source}.json"
    Path(name).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    for key, value in result.items():
        if key != "sql":
            print(f"{key:40} {value}")


if __name__ == "__main__":
    main()
