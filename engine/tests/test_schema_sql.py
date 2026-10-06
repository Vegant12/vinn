"""engine/tests/test_schema_sql.py -- DDL contract tests for infra/schema.sql (03-01-PLAN Task 3).

Tests 1-6 parse the SQL text directly and need no database, so the DATA-05/10/16/17 contract is
enforced even on a machine with no Postgres running. Test 7 is the one live-database exception,
gated behind `--run-integration` + the `pg_conn` fixture (see conftest.py).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "infra" / "schema.sql"
SCHEMA_TEXT = SCHEMA_PATH.read_text(encoding="utf-8")

FACT_TABLES_REQUIRING_SOURCE_AS_OF = (
    "ohlcv",
    "flow",
    "index_daily",
    "ticker_flags",
    "announcements",
    "corporate_actions",
    "financials",
    "ownership",
    "macro",
    "indicators",
    "trigger_runs",
    "triggers",
    "risk_verdicts",
    "manual_kpis",
)

FACT_TABLES_WITH_PRIMARY_KEY = FACT_TABLES_REQUIRING_SOURCE_AS_OF


def table_body(name: str) -> str:
    """Slice the CREATE TABLE statement body for `name`, from its opening paren to the
    matching `);` that closes the statement (none of this schema's tables nest a bare
    `\n);` inside a CHECK/CONSTRAINT clause, so this simple scan is exact)."""
    marker = f"CREATE TABLE IF NOT EXISTS {name} ("
    start = SCHEMA_TEXT.index(marker)
    end = SCHEMA_TEXT.index("\n);", start)
    return SCHEMA_TEXT[start : end + len("\n);")]


def test_every_fact_table_requires_source_and_as_of() -> None:
    for table in FACT_TABLES_REQUIRING_SOURCE_AS_OF:
        body = table_body(table)
        assert re.search(r"\bsource\s+TEXT NOT NULL\b", body), f"{table} missing source NOT NULL"
        assert re.search(r"\bas_of\s+DATE NOT NULL\b", body), f"{table} missing as_of NOT NULL"


def test_no_free_text_ratio_column() -> None:
    assert "ratio TEXT" not in SCHEMA_TEXT
    body = table_body("corporate_actions")
    assert "ratio_old_shares INTEGER" in body
    assert "ratio_new_shares INTEGER" in body


def test_special_notation_is_an_array() -> None:
    body = table_body("ticker_flags")
    assert re.search(r"special_notation\s+TEXT\[\]", body)


def test_every_fact_table_has_a_natural_primary_key() -> None:
    for table in FACT_TABLES_WITH_PRIMARY_KEY:
        body = table_body(table)
        # announcements satisfies this via its inline `id TEXT PRIMARY KEY` column constraint.
        assert "PRIMARY KEY" in body, f"{table} has no natural-key primary key"


def test_etl_run_log_is_keyed_by_source_and_run_key() -> None:
    body = table_body("etl_run_log")
    assert "PRIMARY KEY (source, run_key)" in body


def test_blueprint_run_log_is_not_created_here() -> None:
    assert "CREATE TABLE IF NOT EXISTS run_log" not in SCHEMA_TEXT


def test_indicators_engine_ver_is_not_null() -> None:
    assert re.search(r"\bengine_ver\s+TEXT NOT NULL\b", table_body("indicators"))


def test_indicators_has_every_blueprint_7_1_field() -> None:
    fields = (
        "sma20", "sma50", "sma200", "ema12", "ema26", "macd", "macd_signal", "macd_hist",
        "rsi14", "stoch_k", "stoch_d", "roc20",
        "atr14", "bb_upper", "bb_mid", "bb_lower", "realized_vol60",
        "vol_ma20", "vol_ratio", "obv", "adtv20_idr",
        "pivot_high", "pivot_low", "dist_to_sma200_pct", "high_52w", "low_52w",
    )
    body = table_body("indicators")
    for field in fields:
        assert field in body, f"{field} missing from indicators DDL"


def test_corporate_actions_subscription_price_is_rights_only() -> None:
    assert "subscription_price_required_for_rights" in SCHEMA_TEXT
    assert (
        "ALTER TABLE corporate_actions ADD COLUMN IF NOT EXISTS subscription_price"
        in SCHEMA_TEXT
    )


def test_trigger_id_check_lists_all_seventeen_rules() -> None:
    from engine.schema.trigger import TRIGGER_IDS

    body = table_body("triggers")
    for trigger_id in TRIGGER_IDS:
        assert trigger_id in body, f"{trigger_id} missing from triggers DDL CHECK"


def test_triggers_columns_match_the_pydantic_model() -> None:
    from engine.schema.risk_verdict import RISK_VERDICT_COLUMNS
    from engine.schema.trigger import TRIGGER_COLUMNS, TRIGGER_RUN_COLUMNS

    triggers_body = table_body("triggers")
    for column in TRIGGER_COLUMNS:
        assert column in triggers_body, f"{column} missing from triggers DDL"

    trigger_runs_body = table_body("trigger_runs")
    for column in TRIGGER_RUN_COLUMNS:
        assert column in trigger_runs_body, f"{column} missing from trigger_runs DDL"

    risk_verdicts_body = table_body("risk_verdicts")
    for column in RISK_VERDICT_COLUMNS:
        assert column in risk_verdicts_body, f"{column} missing from risk_verdicts DDL"


def test_always_escalating_is_never_muted_constraint_exists() -> None:
    assert "CONSTRAINT always_escalating_is_never_muted" in SCHEMA_TEXT


def test_grandfathered_only_warns_constraint_exists() -> None:
    assert "CONSTRAINT grandfathered_only_warns" in SCHEMA_TEXT


def test_conftest_truncates_every_phase5_table() -> None:
    conftest_path = Path(__file__).resolve().parent / "conftest.py"
    conftest_text = conftest_path.read_text(encoding="utf-8")
    for table in ("trigger_runs", "triggers", "risk_verdicts"):
        assert table in conftest_text, f"{table} missing from conftest.py TRUNCATE statement"


@pytest.mark.integration
def test_schema_applies_and_reapplies_cleanly(pg_conn) -> None:  # type: ignore[no-untyped-def]
    import psycopg

    # pg_conn's own fixture setup already applied infra/schema.sql once; apply it again here
    # to prove the DDL is idempotent.
    pg_conn.execute(SCHEMA_TEXT)

    count = pg_conn.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
    ).fetchone()[0]
    assert count >= 11

    with pytest.raises(psycopg.errors.NotNullViolation), pg_conn.transaction():
        pg_conn.execute(
            "INSERT INTO ohlcv (ticker, ts, open, high, low, close, volume, value, as_of) "
            "VALUES ('BBCA', '2026-01-02', 1, 1, 1, 1, 1, 1, '2026-01-02')"
        )


def test_conftest_truncates_manual_kpis() -> None:
    conftest_path = Path(__file__).resolve().parent / "conftest.py"
    assert "manual_kpis" in conftest_path.read_text(encoding="utf-8")


def test_manual_kpis_refuses_cumulative_basis() -> None:
    body = table_body("manual_kpis")
    assert "manual_kpis_basis_known" in body
    assert "'discrete_quarter', 'point_in_time'" in body


def test_ta_pivots_has_every_column() -> None:
    from engine.ta.types import TA_PIVOT_COLUMNS

    body = table_body("ta_pivots")
    for name in (*TA_PIVOT_COLUMNS, "ingested_at"):
        assert re.search(rf"\b{name}\b", body), f"ta_pivots missing {name}"


def test_ta_pivots_ta_engine_ver_not_null_no_default() -> None:
    body = table_body("ta_pivots")
    assert re.search(r"\bta_engine_ver\s+TEXT NOT NULL,", body)
    line = next(ln for ln in body.splitlines() if ln.strip().startswith("ta_engine_ver"))
    assert "DEFAULT" not in line


def test_ta_pivots_primary_key_and_checks() -> None:
    body = table_body("ta_pivots")
    assert "PRIMARY KEY (ticker, timeframe, formation_date, kind)" in body
    assert "CHECK (timeframe IN ('daily', 'weekly', 'monthly'))" in body
    assert "CHECK (kind IN ('high', 'low'))" in body
    assert "CHECK (confirmed_date > formation_date)" in body
    assert re.search(r"\bsource\s+TEXT NOT NULL\b", body)
    assert re.search(r"\bcomputed_as_of\s+DATE NOT NULL\b", body)


def test_ta_pivots_no_hypertable() -> None:
    assert "create_hypertable" not in table_body("ta_pivots")


def test_conftest_truncates_ta_pivots() -> None:
    conftest_path = Path(__file__).resolve().parent / "conftest.py"
    assert "ta_pivots" in conftest_path.read_text(encoding="utf-8")


@pytest.mark.integration
def test_ta_pivots_constraints_enforced(pg_conn) -> None:  # type: ignore[no-untyped-def]
    import psycopg

    cols = (
        "ticker, timeframe, formation_date, kind, confirmed_date, price, "
        "ta_engine_ver, source, computed_as_of"
    )
    ins = f"INSERT INTO ta_pivots ({cols}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
    ok = (
        "BBCA", "daily", "2026-01-05", "high", "2026-01-07", 100, "1.0.0", "COMPUTED", "2026-01-07",
    )
    with pytest.raises(psycopg.errors.CheckViolation), pg_conn.transaction():
        pg_conn.execute(ins, (*ok[:4], "2026-01-05", *ok[5:]))
    with pytest.raises(psycopg.errors.CheckViolation), pg_conn.transaction():
        pg_conn.execute(ins, (ok[0], "hourly", *ok[2:]))
    with pytest.raises(psycopg.errors.NotNullViolation), pg_conn.transaction():
        pg_conn.execute(
            "INSERT INTO ta_pivots (ticker, timeframe, formation_date, kind, confirmed_date, "
            "price, source, computed_as_of) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (*ok[:6], *ok[7:]),
        )
