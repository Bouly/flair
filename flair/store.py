"""ClickHouse : tout y atterrit — données, prévisions, sorties d'agents, décisions.

Les identifiants viennent du fichier .env (voir .env.example).
"""

from __future__ import annotations

import os
import secrets

import clickhouse_connect
from dotenv import load_dotenv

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
            source LowCardinality(String)
        ) ENGINE = ReplacingMergeTree ORDER BY (clinic, cat_key)""",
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
    )


def create_schema(client) -> None:
    db = database()
    client.command(f"CREATE DATABASE IF NOT EXISTS {db}")
    for ddl in TABLES.values():
        client.command(ddl.format(db=db))


def create_team_user(client, user: str = "flair_team") -> str:
    """Crée un compte SQL pour l'équipe, limité à la base du projet. Rend le mot de passe."""
    db = database()
    password = secrets.token_urlsafe(18) + "aA1!"
    client.command(f"CREATE USER OR REPLACE {user} IDENTIFIED WITH sha256_password BY %(p)s", parameters={"p": password})
    client.command(f"GRANT SELECT, INSERT, ALTER, CREATE TABLE, DROP TABLE, TRUNCATE ON {db}.* TO {user}")
    return password
