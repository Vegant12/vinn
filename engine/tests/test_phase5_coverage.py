"""Live-database assertions that Phase 5's ROADMAP success criteria hold against whatever is
actually loaded. Every test carries the `integration` marker and SKIPS (never fails) when its
table is empty -- this file is harmless before the trigger/risk engines have ever been run and
load-bearing after they have.

Deliberately NOT the shared conftest.py `pg_conn` fixture: that fixture wipes every fact table
clean on teardown (correct discipline for the per-module ETL integration tests, which write
throwaway rows and must not leak state between tests) -- reusing it here would destroy real
trigger_runs/triggers/risk_verdicts history the moment this file's first test finished.
`live_conn` below is read-mostly (idempotently (re)applies infra/schema.sql, wipes nothing) and
resolves the DSN the same way engine/etl/db.py does: `IDX_POSTGRES_DSN` preferred, falling back
to `IDX_POSTGRES_TEST_DSN` only if the former is unset -- mirroring engine/tests/
test_phase3_coverage.py's own `live_conn` fixture exactly.
"""
from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from engine.etl.db import SCHEMA_PATH
from engine.schema.trigger import ALWAYS_ESCALATING
from engine.triggers.mutes import load_mutes
from engine.triggers.positions import load_holdings

QUIET_RATE_FLOOR = 0.80
MIN_ROWS_FOR_RATE = 60


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


def _table_row_count(conn: psycopg.Connection[Any], table: str) -> int:
    if table not in {"trigger_runs", "triggers", "risk_verdicts"}:
        raise ValueError(f"unexpected table: {table!r}")
    row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 -- whitelisted above
    return int(row[0]) if row else 0


@pytest.mark.integration
def test_criterion_1_every_rule_evaluates_and_fired_rows_carry_evidence(
    live_conn: psycopg.Connection[Any],
) -> None:
    """ROADMAP criterion 1. All sixteen trigger rules plus T_AUTO_REJECT evaluate for a given
    date, each firing carries the evidence payload that produced it, and always-escalating
    triggers are identifiable independently of any LLM tier (via the stored `always_escalates`
    column, not a re-derivation)."""
    if _table_row_count(live_conn, "trigger_runs") == 0:
        pytest.skip("trigger_runs is empty -- the trigger engine has not been run yet")

    latest_row = live_conn.execute("SELECT max(ts) FROM trigger_runs").fetchone()
    assert latest_row is not None
    latest_date = latest_row[0]

    run_row = live_conn.execute(
        "SELECT tickers_evaluated FROM trigger_runs WHERE ts = %(ts)s", {"ts": latest_date}
    ).fetchone()
    assert run_row is not None
    assert run_row[0] > 0, f"trigger_runs row for {latest_date} has tickers_evaluated == 0"

    fired_rows = live_conn.execute(
        "SELECT trigger_id, evidence, always_escalates FROM triggers WHERE ts = %(ts)s",
        {"ts": latest_date},
    ).fetchall()
    for trigger_id, evidence, always_escalates in fired_rows:
        assert evidence, f"{trigger_id} on {latest_date} has empty evidence"
        assert always_escalates == (trigger_id in ALWAYS_ESCALATING), (
            f"{trigger_id} on {latest_date}: stored always_escalates={always_escalates} "
            f"disagrees with ALWAYS_ESCALATING membership"
        )


@pytest.mark.integration
def test_criterion_2_quiet_day_rate_exceeds_eighty_percent(
    live_conn: psycopg.Connection[Any],
) -> None:
    """ROADMAP criterion 2 (GATE). Asserts the LOADED data's quiet-day rate, which is a
    different question from engine/tests/test_trigger_replay.py's fixture-backed gate: this test
    measures whatever the engine has actually written to `trigger_runs` on this database (real
    runs, real fixtures, or both, depending on what has executed here), while
    test_trigger_replay.py measures exactly one committed 252-day fixture window. Both answers
    are wanted; neither substitutes for the other. Skips below MIN_ROWS_FOR_RATE rows because a
    rate computed over a handful of dates is not a meaningful signal either way."""
    total = _table_row_count(live_conn, "trigger_runs")
    if total < MIN_ROWS_FOR_RATE:
        pytest.skip(
            f"trigger_runs has only {total} rows, need >= {MIN_ROWS_FOR_RATE} for a "
            "meaningful quiet-day rate"
        )

    quiet_row = live_conn.execute(
        "SELECT count(*) FROM trigger_runs WHERE trigger_count = 0"
    ).fetchone()
    assert quiet_row is not None
    quiet = int(quiet_row[0])
    rate = quiet / total
    assert rate > QUIET_RATE_FLOOR, (
        f"quiet-day rate on the loaded database is {rate:.4f} ({quiet}/{total}), expected > "
        f"{QUIET_RATE_FLOOR}"
    )


@pytest.mark.integration
def test_criterion_3_mutes_are_bounded_and_never_always_escalating(
    live_conn: psycopg.Connection[Any],
) -> None:
    """ROADMAP criterion 3. A thin, illiquid name does not fire on noise because absolute floors
    apply alongside ratio thresholds (proven at the unit level by
    engine/tests/test_trigger_floors.py, run in CI's `trigger-replay` job); this test proves the
    mute half: a trigger can be muted for a named ticker with an expiry date, and never
    permanently or for an always-escalating rule."""
    mutes = load_mutes()  # raises on load if any mute violates the schema -- see Mute._coherent
    for mute in mutes:
        assert mute.expiry > mute.added, f"mute {mute} has expiry <= added"
        assert mute.trigger_id not in ALWAYS_ESCALATING, (
            f"mute {mute} names an always-escalating rule -- Mute._coherent should have "
            "rejected this at load time"
        )

    if _table_row_count(live_conn, "triggers") == 0:
        pytest.skip("triggers is empty -- the trigger engine has not been run yet")

    bad_row = live_conn.execute(
        "SELECT count(*) FROM triggers WHERE always_escalates AND muted"
    ).fetchone()
    assert bad_row is not None
    assert bad_row[0] == 0, (
        f"{bad_row[0]} triggers row(s) are both always_escalates and muted -- the blueprint "
        "7.2 HARD RULE / D-09 forbids this"
    )


@pytest.mark.integration
def test_criterion_4_risk_verdicts_are_complete_and_coherent(
    live_conn: psycopg.Connection[Any],
) -> None:
    """ROADMAP criterion 4. The risk checker returns a verdict rather than an opinion:
    (The single-position, sector and top-five concentration clauses and the grandfathering
    clause were retired in Phase 17, 2026-10-02; the completeness assertion below now covers
    the live checks only.) Any ticker flag blocks
    entry, correlated-cluster exposure warns, and the liquidity gate fails closed when ADTV is
    derived rather than reported."""
    if _table_row_count(live_conn, "risk_verdicts") == 0:
        pytest.skip("risk_verdicts is empty -- the risk engine has not been run yet")

    latest_row = live_conn.execute("SELECT max(ts) FROM risk_verdicts").fetchone()
    assert latest_row is not None
    latest_date = latest_row[0]

    check_ids = {
        row[0]
        for row in live_conn.execute(
            "SELECT DISTINCT check_id FROM risk_verdicts WHERE ts = %(ts)s", {"ts": latest_date}
        ).fetchall()
    }
    # correlated_cluster only writes a row when measure_correlation finds >= 2 tickers in a
    # cluster (engine/risk/engine.py) -- absent is a legitimate "no cluster today" outcome, not
    # a missing-row bug, so it is the one check_id excluded from the completeness assertion.
    expected = {"liquidity", "ticker_flag"}
    missing = expected - check_ids
    assert not missing, f"risk_verdicts for {latest_date} is missing check_id(s): {missing}"

    grandfathered_rows = live_conn.execute(
        "SELECT check_id, subject, verdict FROM risk_verdicts "
        "WHERE ts = %(ts)s AND grandfathered",
        {"ts": latest_date},
    ).fetchall()
    for check_id, subject, verdict in grandfathered_rows:
        assert verdict == "WARN", (
            f"{check_id}/{subject} on {latest_date} is grandfathered but verdict={verdict!r}, "
            "expected WARN (RISK-04)"
        )

    liquidity_rows = live_conn.execute(
        "SELECT subject, verdict, evidence FROM risk_verdicts "
        "WHERE ts = %(ts)s AND check_id = 'liquidity'",
        {"ts": latest_date},
    ).fetchall()
    for subject, verdict, evidence in liquidity_rows:
        fail_closed_reason = (evidence or {}).get("fail_closed_reason")
        assert not (verdict == "PASS" and fail_closed_reason is not None), (
            f"liquidity/{subject} on {latest_date} is PASS but evidence carries "
            f"fail_closed_reason={fail_closed_reason!r} -- the liquidity gate must fail closed, "
            "never PASS, when ADTV is derived rather than reported"
        )


@pytest.mark.integration
def test_criterion_5_positions_read_without_a_database(live_conn: psycopg.Connection[Any]) -> None:
    """ROADMAP criterion 5. The engine produces its trigger set and risk verdict reading
    position files from a shallow git clone with no journal service present. `live_conn` is
    accepted but unused here -- the point of this test is that the assertion below holds
    regardless of whether a database is configured, and asserting it inside this file (not only
    in engine/tests/test_triggers_git_only.py) keeps the ROADMAP-criterion-to-test mapping
    one-to-one for this coverage suite."""
    holdings = load_holdings()
    assert holdings, "load_holdings() over the real repository returned no HOLDING positions"

    # Fresh interpreter required -- an in-process check would see modules this test file (or an
    # earlier test) already imported, which would make the assertion meaningless. Mirrors
    # engine/tests/test_triggers_git_only.py::test_positions_module_imports_no_database_or_service.
    code = (
        "import sys; import engine.triggers.positions as m; "
        "bad = [n for n in sys.modules if n.split('.')[0] in {'psycopg'} "
        "or n.startswith('engine.etl') or n.startswith('engine.ingest')]; "
        "print(bad); sys.exit(1 if bad else 0)"
    )
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=repo_root, capture_output=True, text=True,
    )
    assert result.returncode == 0, (
        f"engine.triggers.positions pulled in a database/service module: {result.stdout}"
    )
