"""Backtest de Timestral sur l'activité hebdomadaire des cliniques. Protocole : PREREG.md.

    uv run python -m flair.backtest
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from flair import store
from flair.forecast import Forecaster
from flair.weekly import has_clickhouse, load_series

HORIZON = 8
SEASON = 52
TEST_WEEKS = 52
STEP = 4
RECENT = 8


def origins(n: int) -> list[int]:
    """Positions de la première semaine prévue : de n-52 à n-8, toutes les 4 semaines."""
    return list(range(n - TEST_WEEKS, n - HORIZON + 1, STEP))


def pinball(actual: np.ndarray, quantiles: np.ndarray, levels: np.ndarray) -> float:
    """Somme des pertes quantiles : actual (h,), quantiles (h, niveaux)."""
    diff = actual[:, None] - quantiles
    return float(np.sum(np.maximum(levels * diff, (levels - 1) * diff)))


def verdict(vs_seasonal: float, vs_recent: float) -> str:
    if max(vs_seasonal, vs_recent) > 1.05:
        return "Timestral moins bon"
    if max(vs_seasonal, vs_recent) < 0.95:
        return "Timestral meilleur"
    return "Pas de différence"


def run(forecaster: Forecaster | None = None, source: str = "simulation") -> dict:
    weeks, series, source = load_series(source=source)
    keys = sorted(series)
    values = np.stack([series[key] for key in keys])                 # (séries, semaines)
    n = values.shape[1]
    forecaster = forecaster or Forecaster()

    err = {name: np.zeros(len(keys)) for name in ("timestral", "saisonniere", "recente")}
    loss = np.zeros(len(keys))
    total = np.zeros(len(keys))
    inside = np.zeros(len(keys))
    scored = np.zeros(len(keys))
    rows = []
    made_at = datetime.now(timezone.utc)
    backtest_id = uuid.uuid4().hex[:12]

    for origin in origins(n):
        forecast = forecaster.forecast([row[:origin] for row in values], HORIZON)
        levels = np.array(forecast.levels)
        q10, q50, q90 = forecast.q(0.1), forecast.q(0.5), forecast.q(0.9)
        for i, key in enumerate(keys):
            actual = values[i, origin:origin + HORIZON]
            seasonal = values[i, origin - SEASON:origin - SEASON + HORIZON]
            recent = np.full(HORIZON, np.nanmean(values[i, origin - RECENT:origin]))
            err["timestral"][i] += np.abs(q50[i] - actual).sum()
            err["saisonniere"][i] += np.abs(seasonal - actual).sum()
            err["recente"][i] += np.abs(recent - actual).sum()
            loss[i] += pinball(actual, forecast.quantiles[i], levels)
            total[i] += np.abs(actual).sum()
            inside[i] += np.sum((actual >= q10[i]) & (actual <= q90[i]))
            scored[i] += HORIZON
            for step in range(HORIZON):
                rows.append((backtest_id, made_at, forecaster.model, key[0], key[1],
                             date.fromisoformat(str(weeks[origin])), date.fromisoformat(str(weeks[origin + step])),
                             step + 1, float(actual[step]), float(q10[i, step]), float(q50[i, step]),
                             float(q90[i, step]), float(seasonal[step]), float(recent[step])))

    # Échelle du MASE : erreur de la référence saisonnière sur l'historique d'avant le test.
    train = values[:, : n - TEST_WEEKS]
    scale = np.nanmean(np.abs(train[:, SEASON:] - train[:, :-SEASON]), axis=1)

    vs_seasonal = float(err["timestral"].sum() / err["saisonniere"].sum())
    vs_recent = float(err["timestral"].sum() / err["recente"].sum())
    families: dict[str, dict] = {}
    for name in sorted({key[1] for key in keys}):
        pick = np.array([key[1] == name for key in keys])
        families[name] = {
            "moyenne_par_semaine": round(float(np.nanmean(values[pick, n - TEST_WEEKS:])), 1),
            "vs_saisonniere": round(float(err["timestral"][pick].sum() / err["saisonniere"][pick].sum()), 3),
            "vs_recente": round(float(err["timestral"][pick].sum() / err["recente"][pick].sum()), 3),
            "couverture_q10_q90": round(float(inside[pick].sum() / scored[pick].sum()), 3),
        }
    result = {
        "backtest_id": backtest_id,
        "fait_le": made_at.isoformat(timespec="seconds"),
        "modele": forecaster.model,
        "donnees": source,
        "series": len(keys),
        "origines": len(origins(n)),
        "semaines_notees": int(scored.sum()),
        "premiere_semaine_test": str(weeks[n - TEST_WEEKS]),
        "derniere_semaine_test": str(weeks[n - 1]),
        "erreur_relative_vs_saisonniere": round(vs_seasonal, 3),
        "erreur_relative_vs_recente": round(vs_recent, 3),
        "part_series_meilleures_vs_saisonniere": round(float(np.mean(err["timestral"] < err["saisonniere"])), 3),
        "part_series_meilleures_vs_recente": round(float(np.mean(err["timestral"] < err["recente"])), 3),
        "mase": {name: round(float(np.mean(err[name] / scored / scale)), 3) for name in err},
        "wql_timestral": round(float(2 * loss.sum() / len(levels) / total.sum()), 4),
        "couverture_q10_q90": round(float(inside.sum() / scored.sum()), 3),
        "verdict": verdict(vs_seasonal, vs_recent),
        "familles": families,
    }
    return {"result": result, "rows": rows}


def report(result: dict) -> str:
    lines = [
        f"modèle    : {result['modele']} (CPU)",
        f"données   : {result['donnees']} — {result['series']} séries, {result['origines']} origines, "
        f"{result['semaines_notees']} semaines notées",
        f"test      : du {result['premiere_semaine_test']} au {result['derniere_semaine_test']}, horizon {HORIZON} semaines",
        "",
        f"erreur relative face à « même semaine l'an dernier » : {result['erreur_relative_vs_saisonniere']:.3f} "
        f"(meilleur sur {100 * result['part_series_meilleures_vs_saisonniere']:.0f} % des séries)",
        f"erreur relative face à « moyenne des 8 dernières semaines » : {result['erreur_relative_vs_recente']:.3f} "
        f"(meilleur sur {100 * result['part_series_meilleures_vs_recente']:.0f} % des séries)",
        "MASE      : " + "  ".join(f"{name} {value:.3f}" for name, value in result["mase"].items()),
        f"WQL       : {result['wql_timestral']:.4f}",
        f"q10-q90   : contient {100 * result['couverture_q10_q90']:.1f} % des semaines (attendu 80 %)",
        f"verdict   : {result['verdict']}",
        "",
        f"{'famille':32}{'moy./sem.':>10}{'vs saison':>11}{'vs récent':>11}{'q10-q90':>9}",
    ]
    for name, family in result["familles"].items():
        lines.append(f"{name:32}{family['moyenne_par_semaine']:>10.1f}{family['vs_saisonniere']:>11.3f}"
                     f"{family['vs_recente']:>11.3f}{100 * family['couverture_q10_q90']:>8.0f}%")
    return "\n".join(lines)


def main() -> None:
    source = sys.argv[sys.argv.index("--source") + 1] if "--source" in sys.argv else "simulation"
    out = run(source=source)
    print(report(out["result"]))
    Path("results").mkdir(exist_ok=True)
    stem = "results/backtest" if source == "simulation" else f"results/backtest_{source}"
    size = out["result"]["modele"].rsplit("-", 1)[-1]
    if size != "28M":                                    # les résultats d'un autre modèle n'écrasent pas ceux du 28M
        stem += f"_{size}"
    Path(f"{stem}.json").write_text(json.dumps(out["result"], ensure_ascii=False, indent=2) + "\n")
    Path(f"{stem}.txt").write_text(report(out["result"]) + "\n")
    if has_clickhouse():
        client = store.connect()
        store.create_schema(client)
        client.insert(f"{store.database()}.backtests", out["rows"], column_names=[
            "backtest_id", "made_at", "model", "clinic", "series", "origin", "week", "step", "actual",
            "q10", "q50", "q90", "seasonal_naive", "last_value"])
        print(f"\n{len(out['rows'])} lignes écrites dans ClickHouse (table backtests).")
    else:
        print("\nClickHouse non configuré : résultat écrit dans results/ seulement.")


if __name__ == "__main__":
    main()
