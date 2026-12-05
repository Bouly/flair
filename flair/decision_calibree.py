"""La borne « sûre » tient-elle, avec et sans recalage ? Rejoue 12 décisions par série.

    uv run python -m flair.decision_calibree reel_bilans
    uv run python -m flair.decision_calibree simulation
    uv run python -m flair.decision_calibree reel_aveugle

Protocole dans PREREG.md. Les séries sont lues dans ClickHouse ; rien après l'origine n'est montré.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from flair import backtest, calibrated
from flair.forecast import Forecaster
from flair.weekly import load_series

MIN_PER_WEEK = 2.0        # une série plus petite est écartée (règle écrite avant)


def run(source: str) -> dict:
    weeks, series, label = load_series(source=source)
    keys = sorted(series)
    matrix = np.stack([series[key] for key in keys])
    n = matrix.shape[1]
    test_mean = np.nanmean(matrix[:, n - backtest.TEST_WEEKS:], axis=1)
    kept = test_mean >= MIN_PER_WEEK
    dropped = [f"{clinic} {name} ({mean:.1f}/sem.)" for (clinic, name), mean, keep in zip(keys, test_mean, kept) if not keep]
    keys = [key for key, keep in zip(keys, kept) if keep]
    matrix = matrix[kept]
    forecaster = Forecaster()

    rows = []
    for origin in backtest.origins(n):
        found = calibrated.totals(forecaster, matrix, origin, backtest.HORIZON, raw_rho=0.1)
        actual = matrix[:, origin:origin + backtest.HORIZON].sum(axis=1)
        for i, (clinic, name) in enumerate(keys):
            rows.append({
                "clinique": clinic, "serie": name, "origine": str(weeks[origin]), "reel": float(actual[i]),
                "brut_mediane": round(float(found.raw_median[i]), 1), "brut_q90": round(float(found.raw_q90[i]), 1),
                "mediane": round(float(found.median[i]), 1), "q10": round(float(found.q10[i]), 1),
                "q90": round(float(found.q90[i]), 1), "biais": round(float(found.bias[i]), 3),
                "recale": bool(found.recalibrated[i]),
                "brut_sous_q90": bool(actual[i] <= found.raw_q90[i]), "brut_sous_mediane": bool(actual[i] <= found.raw_median[i]),
                "brut_dans": bool(found.raw_q10[i] <= actual[i] <= found.raw_q90[i]),
                "sous_q90": bool(actual[i] <= found.q90[i]), "sous_mediane": bool(actual[i] <= found.median[i]),
                "dans": bool(found.q10[i] <= actual[i] <= found.q90[i]),
                "erreur_brute": abs(float(found.raw_median[i] - actual[i])), "erreur": abs(float(found.median[i] - actual[i])),
            })

    def share(key, items=rows):
        return round(sum(item[key] for item in items) / len(items), 3)

    total_actual = sum(row["reel"] for row in rows)
    per_series = {}
    for clinic, name in keys:
        items = [row for row in rows if row["clinique"] == clinic and row["serie"] == name]
        per_series[f"{clinic} {name}"] = {
            "moyenne_par_semaine": round(sum(i["reel"] for i in items) / len(items) / backtest.HORIZON, 1),
            "biais_median": round(float(np.median([i["biais"] for i in items])), 2),
            "brut_sous_q90": share("brut_sous_q90", items), "sous_q90": share("sous_q90", items),
            "brut_sous_mediane": share("brut_sous_mediane", items), "sous_mediane": share("sous_mediane", items)}
    return {
        "source": source, "donnees": label, "modele": forecaster.model, "series": len(keys), "decisions": len(rows),
        "series_ecartees": dropped, "decisions_recalees": share("recale"),
        "brut": {"sous_q90": share("brut_sous_q90"), "sous_mediane": share("brut_sous_mediane"),
                 "dans_q10_q90": share("brut_dans"),
                 "erreur_relative_du_total": round(sum(r["erreur_brute"] for r in rows) / total_actual, 4)},
        "recale": {"sous_q90": share("sous_q90"), "sous_mediane": share("sous_mediane"), "dans_q10_q90": share("dans"),
                   "erreur_relative_du_total": round(sum(r["erreur"] for r in rows) / total_actual, 4),
                   "largeur_moyenne_q10_q90_sur_mediane": round(float(np.mean([(r["q90"] - r["q10"]) / r["mediane"] for r in rows if r["mediane"] > 0])), 3)},
        "par_serie": per_series, "detail": rows,
    }


def report(result: dict) -> str:
    raw, fixed = result["brut"], result["recale"]
    lines = [
        f"données : {result['donnees']} — modèle {result['modele']}",
        f"{result['series']} séries, {result['decisions']} décisions ({100 * result['decisions_recalees']:.0f} % recalées)"
        + (f" ; écartées : {', '.join(result['series_ecartees'])}" if result["series_ecartees"] else ""),
        "",
        f"{'':44}{'Timestral brut':>16}{'recalé':>10}{'attendu':>10}",
        f"{'total réel sous le q90 prévu':44}{100 * raw['sous_q90']:>15.0f}%{100 * fixed['sous_q90']:>9.0f}%{'90 %':>10}",
        f"{'total réel sous la médiane prévue':44}{100 * raw['sous_mediane']:>15.0f}%{100 * fixed['sous_mediane']:>9.0f}%{'50 %':>10}",
        f"{'total réel dans la fourchette q10-q90':44}{100 * raw['dans_q10_q90']:>15.0f}%{100 * fixed['dans_q10_q90']:>9.0f}%{'80 %':>10}",
        f"{'erreur de la médiane, en part du total':44}{100 * raw['erreur_relative_du_total']:>15.1f}%{100 * fixed['erreur_relative_du_total']:>9.1f}%",
        f"largeur moyenne de la fourchette recalée : {100 * fixed['largeur_moyenne_q10_q90_sur_mediane']:.0f} % de la médiane",
        "",
        f"{'série':40}{'moy./sem.':>10}{'biais':>7}{'sous q90 brut':>15}{'recalé':>8}{'sous médiane brut':>19}{'recalé':>8}",
    ]
    shown = list(result["par_serie"].items())
    for name, item in shown[:40]:
        lines.append(f"{name:40}{item['moyenne_par_semaine']:>10}{item['biais_median']:>7}{100 * item['brut_sous_q90']:>14.0f}%"
                     f"{100 * item['sous_q90']:>7.0f}%{100 * item['brut_sous_mediane']:>18.0f}%{100 * item['sous_mediane']:>7.0f}%")
    if len(shown) > 40:
        lines.append(f"… et {len(shown) - 40} autres séries (voir le fichier JSON)")
    return "\n".join(lines)


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else "reel_bilans"
    result = run(source)
    text = report(result)
    Path("results").mkdir(exist_ok=True)
    suffix = "" if result["modele"].endswith("28M") else "_" + result["modele"].rsplit("-", 1)[-1]
    Path(f"results/decision_calibree_{source}{suffix}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    Path(f"results/decision_calibree_{source}{suffix}.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
