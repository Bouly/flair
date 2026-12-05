"""La phrase « rappeler N propriétaires reste sûr même au q90 » tient-elle sur de vrais bilans ?

    uv run python -m flair.decision_check              # dépendance réglée sur les séries simulées
    uv run python -m flair.decision_check --rho 0.3    # une autre valeur

Protocole dans PREREG.md, écrit avant. Les totaux par décision et la capacité supposée sont calculés
en SQL dans ClickHouse, à partir du dernier backtest des séries `reel_bilans`.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from flair import store
from flair.plan import TOTAL_RHO, Z90

SOURCE = "reel_bilans"

DECISIONS_SQL = """
WITH latest AS (
    SELECT argMax(backtest_id, made_at) AS id
    FROM {db}.backtests
    WHERE (clinic, series) IN (SELECT clinic, series FROM {db}.clinic_weekly WHERE source = '{source}')
)
SELECT
    b.clinic, b.series, b.origin,
    sum(b.actual) AS total_reel,
    sum(b.q50) AS total_median,
    sum(pow((b.q90 - b.q10) / (2 * {z}), 2)) AS somme_des_variances,
    sum((b.q90 - b.q10) / (2 * {z})) AS somme_des_ecarts,
    any(c.creneaux_par_semaine) AS creneaux_par_semaine,
    count() AS semaines,
    any(b.model) AS modele,
    sum(abs(b.q50 - b.actual)) AS erreur_absolue
FROM {db}.backtests AS b
INNER JOIN (
    -- Capacité supposée : 90e centile des 52 semaines qui précèdent chaque origine.
    SELECT o.clinic AS clinic, o.series AS series, o.origin AS origin, quantileExact(0.9)(w.value) AS creneaux_par_semaine
    FROM (SELECT DISTINCT clinic, series, origin FROM {db}.backtests WHERE backtest_id = (SELECT id FROM latest)) AS o
    INNER JOIN (SELECT clinic, series, week, value FROM {db}.clinic_weekly FINAL WHERE source = '{source}') AS w
        ON w.clinic = o.clinic AND w.series = o.series
    WHERE w.week >= o.origin - 364 AND w.week < o.origin
    GROUP BY o.clinic, o.series, o.origin
) AS c ON c.clinic = b.clinic AND c.series = b.series AND c.origin = b.origin
WHERE b.backtest_id = (SELECT id FROM latest)
GROUP BY b.clinic, b.series, b.origin
ORDER BY b.clinic, b.series, b.origin"""


def verdict(share: float) -> str:
    if share >= 0.85:
        return "la borne sûre tient"
    if share < 0.80:
        return "trop optimiste"
    return "à la limite"


def main() -> None:
    rho = float(sys.argv[sys.argv.index("--rho") + 1]) if "--rho" in sys.argv else TOTAL_RHO
    tag = "_" + sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
    client = store.connect()
    sql = DECISIONS_SQL.format(db=store.database(), source=SOURCE, z=Z90).strip()
    rows = client.query(sql).result_rows
    if not rows:
        raise SystemExit("Aucun backtest sur les séries reel_bilans : lancer d'abord flair.backtest --source reel_bilans")
    decisions, by_series = [], {}
    model = rows[0][9]
    absolute_error = sum(row[10] for row in rows)
    for clinic, series, origin, actual, median, variances, spreads, slots_per_week, weeks, _, _ in rows:
        spread = Z90 * math.sqrt((1 - rho) * variances + rho * spreads ** 2)
        q90 = median + spread
        slots = slots_per_week * weeks
        row = {"clinique": clinic, "serie": series, "origine": str(origin), "total_reel": actual,
               "mediane": round(median, 1), "q90": round(q90, 1), "creneaux": slots,
               "sous_q90": actual <= q90, "sous_mediane": actual <= median,
               "libres_prevus_mediane": round(slots - median, 1), "libres_prevus_q90": round(slots - q90, 1),
               "libres_reels": slots - actual}
        decisions.append(row)
        by_series.setdefault((clinic, series), []).append(row)

    def share(items, key):
        return sum(item[key] for item in items) / len(items)

    under_q90 = share(decisions, "sous_q90")
    result = {
        "modele": model,
        "erreur_absolue_totale": round(absolute_error, 1),
        "decisions": len(decisions),
        "dependance_entre_semaines": rho,
        "part_sous_q90": round(under_q90, 3),
        "part_sous_mediane": round(share(decisions, "sous_mediane"), 3),
        "ecart_moyen_creneaux_libres_mediane": round(
            sum(abs(d["libres_prevus_mediane"] - d["libres_reels"]) for d in decisions) / len(decisions), 1),
        "decisions_ou_le_plan_sur_aurait_sature": sum(1 for d in decisions if not d["sous_q90"]),
        "verdict": verdict(under_q90),
        "par_serie": {f"{clinic} {series}": {
            "decisions": len(items), "moyenne_par_semaine": round(sum(i["total_reel"] for i in items) / len(items) / 8, 1),
            "part_sous_q90": round(share(items, "sous_q90"), 3), "part_sous_mediane": round(share(items, "sous_mediane"), 3)}
            for (clinic, series), items in by_series.items()},
        "detail": decisions,
        "sql": sql,
    }
    Path("results").mkdir(exist_ok=True)
    Path(f"results/decision_reelle{tag}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n")

    lines = [f"modèle : {model} — erreur absolue totale de la médiane : {result['erreur_absolue_totale']} bilans",
             f"{result['decisions']} décisions sur des bilans réels (dépendance entre semaines : {rho}, non réglée sur ces séries)",
             f"total réel resté sous le q90 prévu : {100 * result['part_sous_q90']:.0f} % (attendu 90 %)",
             f"total réel resté sous la médiane   : {100 * result['part_sous_mediane']:.0f} % (attendu 50 %)",
             f"écart moyen sur les créneaux libres à la médiane : {result['ecart_moyen_creneaux_libres_mediane']} créneaux sur 8 semaines",
             f"décisions où le plan « sûr » aurait saturé : {result['decisions_ou_le_plan_sur_aurait_sature']} sur {result['decisions']}",
             f"verdict : {result['verdict']}", "",
             f"{'série':30}{'moy./sem.':>10}{'sous q90':>10}{'sous médiane':>14}"]
    for name, item in result["par_serie"].items():
        lines.append(f"{name:30}{item['moyenne_par_semaine']:>10}{100 * item['part_sous_q90']:>9.0f}%{100 * item['part_sous_mediane']:>13.0f}%")
    lines += ["", f"{'série':28}{'origine':12}{'réel':>6}{'médiane':>9}{'q90':>7}{'créneaux':>10}  tient"]
    for d in decisions:
        lines.append(f"{d['clinique'] + ' ' + d['serie']:28}{d['origine']:12}{d['total_reel']:>6.0f}{d['mediane']:>9}{d['q90']:>7}"
                     f"{d['creneaux']:>10.0f}  {'oui' if d['sous_q90'] else 'NON'}")
    text = "\n".join(lines)
    Path(f"results/decision_reelle{tag}.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
