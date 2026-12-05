"""Charge dans ClickHouse des comptages hebdomadaires RÉELS, sous des noms de clinique anonymes.

    uv run python -m flair.load_real               # data/reel/, source « reel »
    uv run python -m flair.load_real reel_bilans   # data/reel_bilans/, source « reel_bilans »

Lit `data/<source>/<clinique>.txt` (jamais commité) : une ligne par série, `nom|total|v1,v2,...`,
une valeur par semaine à partir du 07/01/2019. Le total sert à vérifier la copie. Les séries sont
coupées au 14/09/2026 (voir PREREG.md).
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from flair import store

FIRST_WEEK = date(2019, 1, 7)
LAST_WEEK = date(2026, 9, 14)


def read(path: Path) -> dict[str, list[float]]:
    series = {}
    for line in path.read_text().splitlines():
        name, total, values = line.strip().split("|")
        numbers = [float(value) for value in values.split(",")]
        if sum(numbers) != float(total):
            raise SystemExit(f"{path.name} / {name} : la somme ne correspond pas au total, copie à refaire")
        series[name] = numbers
    return series


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else "reel"
    if not source.startswith("reel"):
        raise SystemExit("La source doit commencer par « reel ».")
    client = store.connect()
    db = store.database()
    store.create_schema(client)
    client.command(f"ALTER TABLE {db}.clinic_weekly DELETE WHERE source = %(s)s SETTINGS mutations_sync = 1", parameters={"s": source})
    rows = []
    for path in sorted(Path("data", source).glob("*.txt")):
        for name, numbers in read(path).items():
            for index, value in enumerate(numbers):
                week = FIRST_WEEK + timedelta(days=7 * index)
                if week <= LAST_WEEK:
                    rows.append((path.stem, name, week, value, source))
    client.insert(f"{db}.clinic_weekly", rows, column_names=["clinic", "series", "week", "value", "source"],
                  settings={"insert_deduplicate": 0})
    summary = client.query(
        f"SELECT clinic, uniqExact(series), count(), min(week), max(week) FROM {db}.clinic_weekly FINAL "
        "WHERE source = %(s)s GROUP BY clinic ORDER BY clinic", parameters={"s": source}).result_rows
    for clinic, series, count, first, last in summary:
        print(f"clinique {clinic} : {series} séries, {count} lignes, du {first} au {last}")


if __name__ == "__main__":
    main()
