"""ClickHouse : tout y atterrit — données, prévisions, sorties d'agents, décisions.

Les identifiants viennent du fichier .env (voir .env.example).
"""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timezone

import clickhouse_connect
from dotenv import load_dotenv

from flair.llm import span

TABLES = {
    "clinic_weekly": """
        CREATE TABLE IF NOT EXISTS {db}.clinic_weekly (
            clinic LowCardinality(String),
            series LowCardinality(String),
            week Date,
            value Float64,
            source LowCardinality(String)
        ) ENGINE = ReplacingMergeTree ORDER BY (clinic, series, week)""",
    "cats_at_risk": """
        CREATE TABLE IF NOT EXISTS {db}.cats_at_risk (
            clinic LowCardinality(String),
            cat_key String,
            as_of Date,
            age_years Float32,
            score Float32,
            signals Array(String),
            facts Array(String),
            last_weight_kg Float32,
            weight_change_pct Float32,
            source LowCardinality(String),
            species LowCardinality(String) DEFAULT 'chat',
            weight_months_ago Array(Int32),
            weights_kg Array(Float32)
        ) ENGINE = ReplacingMergeTree ORDER BY (clinic, cat_key)""",
    "clinic_capacity": """
        CREATE TABLE IF NOT EXISTS {db}.clinic_capacity (
            clinic LowCardinality(String),
            series LowCardinality(String),
            slots_per_week Float32,
            source LowCardinality(String),
            updated_at DateTime64(3, 'UTC') DEFAULT now64(3)
        ) ENGINE = ReplacingMergeTree(updated_at) ORDER BY (clinic, series)""",
    "forecasts": """
        CREATE TABLE IF NOT EXISTS {db}.forecasts (
            run_id String,
            made_at DateTime64(3, 'UTC'),
            model LowCardinality(String),
            clinic LowCardinality(String),
            series LowCardinality(String),
            origin Date,
            week Date,
            step UInt16,
            q10 Float64,
            q50 Float64,
            q90 Float64,
            levels Array(Float32),
            quantiles Array(Float64)
        ) ENGINE = MergeTree ORDER BY (clinic, series, origin, made_at, week)""",
    "backtests": """
        CREATE TABLE IF NOT EXISTS {db}.backtests (
            backtest_id String,
            made_at DateTime64(3, 'UTC'),
            model LowCardinality(String),
            clinic LowCardinality(String),
            series LowCardinality(String),
            origin Date,
            week Date,
            step UInt16,
            actual Float64,
            q10 Float64,
            q50 Float64,
            q90 Float64,
            seasonal_naive Float64,
            last_value Float64
        ) ENGINE = MergeTree ORDER BY (backtest_id, clinic, series, origin, week)""",
    "agent_outputs": """
        CREATE TABLE IF NOT EXISTS {db}.agent_outputs (
            run_id String,
            at DateTime64(3, 'UTC'),
            agent LowCardinality(String),
            kind LowCardinality(String),
            content String,
            trace_id String
        ) ENGINE = MergeTree ORDER BY (run_id, at)""",
    "proposal_events": """
        CREATE TABLE IF NOT EXISTS {db}.proposal_events (
            proposal_id String,
            run_id String,
            at DateTime64(3, 'UTC'),
            event LowCardinality(String),
            actor String,
            payload String
        ) ENGINE = MergeTree ORDER BY (proposal_id, at)""",
}


def database() -> str:
    load_dotenv()
    return os.environ.get("CLICKHOUSE_DATABASE") or "flair"


def connect():
    """Client ClickHouse à partir du .env. Échoue clairement s'il manque quelque chose."""
    load_dotenv()
    host = os.environ.get("CLICKHOUSE_HOST")
    password = os.environ.get("CLICKHOUSE_PASSWORD")
    if not host or password is None:
        raise SystemExit("CLICKHOUSE_HOST et CLICKHOUSE_PASSWORD manquent dans .env (voir .env.example).")
    secure = os.environ.get("CLICKHOUSE_SECURE", "true").lower() != "false"
    return clickhouse_connect.get_client(
        host=host,
        port=int(os.environ.get("CLICKHOUSE_PORT") or (8443 if secure else 8123)),
        username=os.environ.get("CLICKHOUSE_USER") or "default",
        password=password,
        secure=secure,
        # ClickHouse Cloud a plusieurs répliques : sans ce réglage, une lecture faite juste après une
        # écriture peut tomber sur une réplique pas encore à jour (vu le 05/12 sur la capacité).
        settings={"select_sequential_consistency": 1},
    )


def create_schema(client) -> None:
    db = database()
    client.command(f"CREATE DATABASE IF NOT EXISTS {db}")
    for ddl in TABLES.values():
        client.command(ddl.format(db=db))
    # La table existait avant qu'on y mette des chiens : la colonne s'ajoute sans rien réécrire.
    client.command(f"ALTER TABLE {db}.cats_at_risk ADD COLUMN IF NOT EXISTS species LowCardinality(String) DEFAULT 'chat'")
    # Les pesées de chaque animal, pour tracer sa courbe de poids.
    client.command(f"ALTER TABLE {db}.cats_at_risk ADD COLUMN IF NOT EXISTS weight_months_ago Array(Int32)")
    client.command(f"ALTER TABLE {db}.cats_at_risk ADD COLUMN IF NOT EXISTS weights_kg Array(Float32)")


def create_team_user(client, user: str = "flair_team") -> str:
    """Crée un compte SQL pour l'équipe, limité à la base du projet. Rend le mot de passe."""
    db = database()
    password = secrets.token_urlsafe(18) + "aA1!"
    client.command(f"CREATE USER OR REPLACE {user} IDENTIFIED WITH sha256_password BY %(p)s", parameters={"p": password})
    client.command(f"GRANT SELECT, INSERT, ALTER, CREATE TABLE, DROP TABLE, TRUNCATE ON {db}.* TO {user}")
    return password


HISTORY_SQL = """
SELECT week, value
FROM {db}.clinic_weekly FINAL
WHERE clinic = %(clinic)s AND series = %(series)s
ORDER BY week"""

CAPACITY_SQL = """
SELECT slots_per_week
FROM {db}.clinic_capacity FINAL
WHERE clinic = %(clinic)s AND series = %(series)s"""

BACKTEST_SQL = """
SELECT
    round(sum(abs(q50 - actual)) / sum(abs(seasonal_naive - actual)), 3) AS vs_saisonniere,
    round(sum(abs(q50 - actual)) / sum(abs(last_value - actual)), 3) AS vs_recente,
    round(avg(actual BETWEEN q10 AND q90), 3) AS couverture_q10_q90,
    count() AS semaines_notees,
    any(model) AS modele
FROM {db}.backtests
WHERE clinic = %(clinic)s AND series = %(series)s
  AND backtest_id = (SELECT argMax(backtest_id, made_at) FROM {db}.backtests
                     WHERE clinic = %(clinic)s AND series = %(series)s)"""

TOP_CATS_SQL = """
SELECT cat_key, age_years, score, signals, facts, last_weight_kg, weight_change_pct, weight_months_ago, weights_kg
FROM {db}.cats_at_risk FINAL
WHERE clinic = %(clinic)s AND species = %(species)s
ORDER BY score DESC, cat_key
LIMIT %(n)s"""


class Db:
    """Tout ce que les agents lisent et écrivent. Chaque lecture rend aussi le SQL qui l'a produite."""

    def __init__(self, client=None):
        self.client = client or connect()
        self.database = database()

    def _sql(self, template: str) -> str:
        return template.format(db=self.database).strip()

    def select(self, sql: str) -> list[dict]:
        """Lecture libre de l'agent de données : déjà passée par guard.check_select, et en lecture seule."""
        with span("clickhouse.lecture_libre", sql=sql) as out:
            result = self.client.query(sql, settings={"readonly": 1, "max_execution_time": 20, "max_result_rows": 1000})
            out["lignes"] = len(result.result_rows)
            return [dict(zip(result.column_names, row)) for row in result.result_rows]

    def history(self, clinic: str, series: str):
        sql = self._sql(HISTORY_SQL)
        with span("clickhouse.historique", sql=sql, clinic=clinic, series=series) as out:
            rows = self.client.query(sql, parameters={"clinic": clinic, "series": series}).result_rows
            out["semaines"] = len(rows)
        return [row[0] for row in rows], [float(row[1]) for row in rows], sql

    def capacity(self, clinic: str, series: str) -> float | None:
        with span("clickhouse.capacite", sql=self._sql(CAPACITY_SQL), clinic=clinic, series=series) as out:
            rows = self.client.query(self._sql(CAPACITY_SQL), parameters={"clinic": clinic, "series": series}).result_rows
            out["creneaux_par_semaine"] = float(rows[0][0]) if rows else None
        return float(rows[0][0]) if rows else None

    def backtest_error(self, clinic: str, series: str) -> dict | None:
        with span("clickhouse.backtest", sql=self._sql(BACKTEST_SQL), clinic=clinic, series=series):
            result = self.client.query(self._sql(BACKTEST_SQL), parameters={"clinic": clinic, "series": series})
        row = result.result_rows[0] if result.result_rows else None
        if not row or not row[3]:
            return None
        return dict(zip(result.column_names, row))

    def top_cats(self, clinic: str, n: int, species: str = "chat", signals: list[str] | None = None) -> list[dict]:
        """Les animaux les plus à risque d'une clinique, pour une espèce ; `signals` ne garde que ceux d'une maladie."""
        sql = self._sql(TOP_CATS_SQL)
        parameters = {"clinic": clinic, "n": int(n), "species": species}
        if signals:
            sql = sql.replace("ORDER BY", "AND hasAny(signals, %(signals)s)\nORDER BY")
            parameters["signals"] = list(signals)
        with span("clickhouse.animaux_a_risque", sql=sql, clinic=clinic, n=int(n), species=species) as out:
            result = self.client.query(sql, parameters=parameters)
            out["animaux"] = len(result.result_rows)
        return [dict(zip(result.column_names, row)) for row in result.result_rows]

    def save_forecast(self, rows: list[tuple]) -> None:
        self.client.insert(f"{self.database}.forecasts", rows, column_names=[
            "run_id", "made_at", "model", "clinic", "series", "origin", "week", "step", "q10", "q50", "q90",
            "levels", "quantiles"])

    def save_output(self, run_id: str, at, agent: str, kind: str, content: str, trace_id: str) -> None:
        self.client.insert(f"{self.database}.agent_outputs", [(run_id, at, agent, kind, content, trace_id)],
                           column_names=["run_id", "at", "agent", "kind", "content", "trace_id"])

    def add_event(self, proposal_id: str, run_id: str, at, event: str, actor: str, payload: str) -> None:
        self.client.insert(f"{self.database}.proposal_events", [(proposal_id, run_id, at, event, actor, payload)],
                           column_names=["proposal_id", "run_id", "at", "event", "actor", "payload"])

    def events(self, proposal_id: str) -> list[dict]:
        result = self.client.query(
            f"SELECT proposal_id, run_id, at, event, actor, payload FROM {self.database}.proposal_events "
            "WHERE proposal_id = %(id)s ORDER BY at", parameters={"id": proposal_id})
        return [dict(zip(result.column_names, row)) for row in result.result_rows]

    def pending(self) -> list[dict]:
        """Les propositions dont le dernier événement est « proposed » ou « question »."""
        result = self.client.query(
            f"SELECT proposal_id, argMax(event, at) AS last_event, argMax(run_id, at) AS run_id, min(at) AS created_at, "
            f"argMin(payload, at) AS payload FROM {self.database}.proposal_events GROUP BY proposal_id "
            "HAVING last_event IN ('proposed', 'question') ORDER BY created_at DESC")
        return [dict(zip(result.column_names, row)) for row in result.result_rows]

    def outputs(self, run_id: str) -> list[dict]:
        result = self.client.query(
            f"SELECT at, agent, kind, content, trace_id FROM {self.database}.agent_outputs WHERE run_id = %(r)s ORDER BY at",
            parameters={"r": run_id})
        return [dict(zip(result.column_names, row)) for row in result.result_rows]

    def last_run(self) -> str | None:
        rows = self.client.query(
            f"SELECT argMax(run_id, at) FROM {self.database}.agent_outputs WHERE kind = 'bilan'").result_rows
        return rows[0][0] if rows and rows[0][0] else None

    def trace_of(self, run_id: str) -> str:
        rows = self.client.query(
            f"SELECT anyIf(trace_id, trace_id != '') FROM {self.database}.agent_outputs WHERE run_id = %(r)s",
            parameters={"r": run_id}).result_rows
        return rows[0][0] if rows else ""

    def set_capacity(self, clinic: str, series: str, slots_per_week: float, source: str) -> None:
        # La ligne la plus récente gagne (ReplacingMergeTree sur updated_at). Sans cette date, une valeur
        # déjà insérée une fois à l'identique était ignorée et l'ancienne capacité restait en place.
        self.client.insert(f"{self.database}.clinic_capacity",
                           [(clinic, series, slots_per_week, source, datetime.now(timezone.utc))],
                           column_names=["clinic", "series", "slots_per_week", "source", "updated_at"])

    def runs(self, limit: int = 40) -> list[dict]:
        """Les exécutions enregistrées, de la plus récente à la plus ancienne."""
        result = self.client.query(
            f"SELECT run_id, min(at) AS debut, count() AS sorties, anyIf(content, kind = 'bilan') AS bilan, "
            f"countIf(kind = 'proposition') > 0 AS campagne, countIf(kind = 'question') > 0 AS question, "
            f"anyIf(content, kind = 'demande') AS demande "
            f"FROM {self.database}.agent_outputs GROUP BY run_id ORDER BY debut DESC LIMIT %(n)s", parameters={"n": int(limit)})
        return [dict(zip(result.column_names, row)) for row in result.result_rows]
