"""Crée les tables et charge les données simulées dans ClickHouse.

    uv run python -m flair.load            # tables + données
    uv run python -m flair.load --team     # en plus : un compte SQL pour l'équipe, écrit dans .env.team
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

from flair import cats, clinics, store

SOURCE = "simulation"
# Recharger après une suppression réinsère des blocs identiques, que ClickHouse Cloud ignorerait sinon.
NO_DEDUP = {"insert_deduplicate": 0}


def main() -> None:
    client = store.connect()
    db = store.database()
    store.create_schema(client)

    client.command(f"ALTER TABLE {db}.clinic_weekly DELETE WHERE source = '{SOURCE}' SETTINGS mutations_sync = 1")
    simulated = clinics.simulate()
    weekly = [(clinic, series, date.fromisoformat(week), value, SOURCE) for clinic, series, week, value in simulated]
    client.insert(f"{db}.clinic_weekly", weekly, column_names=["clinic", "series", "week", "value", "source"], settings=NO_DEDUP)

    client.command(f"ALTER TABLE {db}.clinic_capacity DELETE WHERE source = '{SOURCE}' SETTINGS mutations_sync = 1")
    client.insert(f"{db}.clinic_capacity", [(*row, SOURCE) for row in clinics.capacity(simulated)],
                  column_names=["clinic", "series", "slots_per_week", "source"], settings=NO_DEDUP)

    load_animals(client)

    series = client.query(f"SELECT uniqExact(clinic, series), count(), min(week), max(week) FROM {db}.clinic_weekly").result_rows[0]
    print(f"clinic_weekly : {series[0]} séries, {series[1]} lignes, du {series[2]} au {series[3]}")
    print(f"cats_at_risk  : {client.query(f'SELECT count() FROM {db}.cats_at_risk').result_rows[0][0]} chats signalés")

    if "--team" in sys.argv:
        password = store.create_team_user(client)
        host = os.environ.get("CLICKHOUSE_HOST", "")
        Path(".env.team").write_text(
            "# À partager avec l'équipe par message privé. Ne pas commiter.\n"
            f"CLICKHOUSE_HOST={host}\nCLICKHOUSE_PORT={os.environ.get('CLICKHOUSE_PORT', '443')}\nCLICKHOUSE_USER=flair_team\nCLICKHOUSE_PASSWORD={password}\n"
            f"CLICKHOUSE_DATABASE={db}\n")
        print("Compte équipe créé : identifiants écrits dans .env.team (non commité).")


def load_animals(client) -> None:
    """Recharge les animaux signalés (chats et chiens simulés), avec leurs pesées."""
    db = store.database()
    client.command(f"ALTER TABLE {db}.cats_at_risk DELETE WHERE source = '{SOURCE}' SETTINGS mutations_sync = 1")
    as_of = date.fromisoformat(cats.AS_OF)
    flagged = [(c.clinic, c.cat_key, as_of, c.age_years, c.score, c.signals, c.facts, c.last_weight_kg,
                c.weight_change_pct, SOURCE, "chat", c.weight_months_ago, c.weights_kg) for c in cats.at_risk()]
    flagged += [(d.clinic, d.cat_key, as_of, d.age_years, d.score, d.signals, d.facts, d.last_weight_kg,
                 d.weight_change_pct, SOURCE, "chien", d.weight_months_ago, d.weights_kg) for d in cats.dogs_at_risk()]
    client.insert(f"{db}.cats_at_risk", flagged, column_names=[
        "clinic", "cat_key", "as_of", "age_years", "score", "signals", "facts", "last_weight_kg",
        "weight_change_pct", "source", "species", "weight_months_ago", "weights_kg"], settings=NO_DEDUP)



if __name__ == "__main__":
    main()
