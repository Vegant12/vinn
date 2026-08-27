"""engine/tests/test_phase999_1_coverage.py -- requirement-to-artifact coverage assertions for
Phase 999.1 (fundamental ratio computation: NIM, CASA, credit cost, net gearing).

Mirrors test_phase6_coverage.py's/test_phase8_coverage.py's role -- a single file asserting the
PHASE's own durable end-state guarantees hold, not any single plan's output. The static
assertions (registry shape, KNOWN_GAPS text, the A4 allowlist link, the compute-plane
boundary) need no Postgres and never skip. The live-database assertions -- whether the real
`fundamental_ratios` table actually holds BBCA's and CBDK's invalidator ratios after the
999.1-07 backfill -- carry the `integration` marker and use a dedicated `live_conn` fixture
deliberately NOT conftest.py's shared `pg_conn` fixture: that fixture wipes every fact table on
teardown, which would destroy the real backfilled ratios this file exists to check.
`live_conn` mirrors test_phase5_coverage.py's/test_phase6_coverage.py's `live_conn` exactly:
`IDX_POSTGRES_DSN` preferred, `IDX_POSTGRES_TEST_DSN` as a fallback, skip (never fail) if both
are unset.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio
import psycopg
import pytest

from engine.compute.ratio_registry import load_fundamental_ratios, ratios_for_sector, sector_of
from engine.compute.version import RATIO_ENGINE_VER
from engine.etl.db import SCHEMA_PATH
from engine.etl.financial_items import KNOWN_GAPS
from engine.schema.fundamental_ratios import slot_item_keys

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_SERVERS_ROOT = REPO_ROOT / "mcp_servers"
AGENTS_DIR = REPO_ROOT / ".claude" / "agents"

BBCA_RATIO_KEYS: tuple[str, ...] = ("net_interest_margin", "casa_ratio", "credit_cost")


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


# ---------------------------------------------------------------------------
# Registry -- every ratio positions/BBCA.md and positions/CBDK.md invalidators need is
# declared in policy/fundamental-ratios.yml.
# ---------------------------------------------------------------------------


def test_registry_covers_every_bbca_invalidator_ratio() -> None:
    """positions/BBCA.md names NIM, CASA and credit cost. All three must be declared."""
    registry = load_fundamental_ratios()
    bank_ratios = {r.key for r in ratios_for_sector(registry, sector_of("BBCA"))}
    assert set(BBCA_RATIO_KEYS) <= bank_ratios, (
        f"policy/fundamental-ratios.yml is missing one of {BBCA_RATIO_KEYS} for BBCA's sector"
    )


def test_registry_covers_the_cbdk_net_gearing_invalidator() -> None:
    """positions/CBDK.md names net gearing. It must be declared for CBDK's sector."""
    registry = load_fundamental_ratios()
    general_ratios = {r.key for r in ratios_for_sector(registry, sector_of("CBDK"))}
    assert "net_gearing" in general_ratios, (
        "policy/fundamental-ratios.yml is missing net_gearing for CBDK's sector"
    )


def test_known_gaps_no_longer_claims_these_ratios_are_uncomputable() -> None:
    """KNOWN_GAPS records genuinely uncomputable items (CBDK marketing sales, BBRI NPL ratios).
    None of its entries may claim NIM/CASA/credit-cost/net-gearing are uncomputable -- that
    claim was true before this phase (Phase 9's sign-off finding) and must not survive it."""
    forbidden = ("net_interest_margin", "casa_ratio", "credit_cost", "net_gearing", "nim", "casa")
    for gap_key, gap_text in KNOWN_GAPS.items():
        haystack = f"{gap_key} {gap_text}".lower()
        for term in forbidden:
            assert term not in haystack, (
                f"KNOWN_GAPS[{gap_key!r}] still names {term!r} -- the 999.1 ratio engine "
                "computes it now"
            )


# ---------------------------------------------------------------------------
# A4 allowlist link -- the token named in a4.md's frontmatter is a real, registered tool.
# ---------------------------------------------------------------------------


def test_a4_can_reach_the_ratio_tool() -> None:
    """The end-to-end allowlist link: a4.md names the token AND the server registers it."""
    text = (AGENTS_DIR / "a4.md").read_text(encoding="utf-8")
    assert "mcp__idx-data__get_fundamental_ratios" in text, (
        "a4.md's tools: allowlist does not name get_fundamental_ratios"
    )

    from mcp_servers.idx_data.server import mcp as idx_data_mcp

    names = {tool.name for tool in anyio.run(idx_data_mcp.list_tools)}
    assert "get_fundamental_ratios" in names, (
        "idx-data does not register get_fundamental_ratios -- the allowlist token names a "
        "tool that does not exist"
    )


# ---------------------------------------------------------------------------
# CLAUDE.md's four-plane rule -- LLMs never compute numbers that code could compute. No raw
# component item_key may appear anywhere under mcp_servers/ or .claude/agents/ except as
# opaque returned data (never as a formula the caller could reconstruct arithmetic from).
# ---------------------------------------------------------------------------


def test_no_ratio_arithmetic_exists_outside_the_compute_plane() -> None:
    """CLAUDE.md: LLMs never compute numbers that code could compute. Assert that no MCP tool
    module and no agent definition contains a division over financial item_keys -- the ratio
    keys must appear in mcp_servers/ only as returned data, never as a formula."""
    registry = load_fundamental_ratios()
    item_keys: set[str] = set()
    for ratio in registry.ratios:
        for slot in (*ratio.numerator, *ratio.numerator_less, *ratio.denominator):
            item_keys.update(slot_item_keys(slot))

    offenders: list[str] = []
    for root in (MCP_SERVERS_ROOT, AGENTS_DIR):
        for pattern in ("*.py", "*.md"):
            for path in sorted(root.rglob(pattern)):
                text = path.read_text(encoding="utf-8")
                for key in item_keys:
                    if re.search(rf"\b{re.escape(key)}\b", text):
                        offenders.append(f"{path}: {key}")
    assert offenders == [], (
        "raw component item_key(s) found under mcp_servers/ or .claude/agents/ -- ratio "
        f"arithmetic belongs only in the compute plane, never the MCP or agent tier: "
        f"{offenders}"
    )


# ---------------------------------------------------------------------------
# Live-database assertions -- the real fundamental_ratios table after the 999.1-07 backfill.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_bbca_invalidator_ratios_are_all_present(live_conn: psycopg.Connection[Any]) -> None:
    """After the backfill, BBCA has a non-null net_interest_margin, casa_ratio and credit_cost
    for its most recent FY period."""
    period_row = live_conn.execute(
        "SELECT MAX(period) FROM fundamental_ratios WHERE ticker = 'BBCA' AND period LIKE '%FY'"
    ).fetchone()
    assert period_row is not None and period_row[0] is not None, (
        "fundamental_ratios has no BBCA FY period -- run the 999.1-07 backfill first"
    )
    period = period_row[0]
    rows = live_conn.execute(
        "SELECT ratio_key, value FROM fundamental_ratios "
        "WHERE ticker = 'BBCA' AND period = %(period)s AND ratio_key = ANY(%(keys)s)",
        {"period": period, "keys": list(BBCA_RATIO_KEYS)},
    ).fetchall()
    found = dict(rows)
    for key in BBCA_RATIO_KEYS:
        assert key in found, f"BBCA {period} is missing a {key} row"
        assert found[key] is not None, f"BBCA {period}'s {key} is NULL"


@pytest.mark.integration
def test_cbdk_net_gearing_is_present(live_conn: psycopg.Connection[Any]) -> None:
    """After the backfill, CBDK has a non-null net_gearing for its most recent FY period."""
    period_row = live_conn.execute(
        "SELECT MAX(period) FROM fundamental_ratios WHERE ticker = 'CBDK' AND period LIKE '%FY'"
    ).fetchone()
    assert period_row is not None and period_row[0] is not None, (
        "fundamental_ratios has no CBDK FY period -- run the 999.1-07 backfill first"
    )
    period = period_row[0]
    row = live_conn.execute(
        "SELECT value FROM fundamental_ratios "
        "WHERE ticker = 'CBDK' AND period = %(period)s AND ratio_key = 'net_gearing'",
        {"period": period},
    ).fetchone()
    assert row is not None, f"CBDK {period} has no net_gearing row"
    assert row[0] is not None, f"CBDK {period}'s net_gearing is NULL"


@pytest.mark.integration
def test_no_stored_ratio_violates_the_value_gap_invariant(
    live_conn: psycopg.Connection[Any],
) -> None:
    """Belt and braces against the DDL CHECK: no row has both a value and a gap, or neither."""
    rows = live_conn.execute(
        "SELECT ticker, period, ratio_key, value, missing_inputs FROM fundamental_ratios"
    ).fetchall()
    assert rows, "fundamental_ratios is empty -- run the 999.1-07 backfill first"
    for ticker, period, ratio_key, value, missing_inputs in rows:
        has_value = value is not None
        has_gap = bool(missing_inputs)
        assert has_value != has_gap, (
            f"{ticker}/{period}/{ratio_key} violates the value/gap invariant: "
            f"value={value!r} missing_inputs={missing_inputs!r}"
        )


@pytest.mark.integration
def test_every_stored_ratio_carries_the_current_engine_ver(
    live_conn: psycopg.Connection[Any],
) -> None:
    """A row stamped with a stale engine_ver after a formula change is indistinguishable from
    a fresh one without this check (IND-03's rule, applied to the ratio compute plane)."""
    rows = live_conn.execute("SELECT DISTINCT engine_ver FROM fundamental_ratios").fetchall()
    assert rows, "fundamental_ratios is empty -- run the 999.1-07 backfill first"
    versions = {row[0] for row in rows}
    assert versions == {RATIO_ENGINE_VER}, (
        f"fundamental_ratios carries engine_ver(s) {versions}, expected only "
        f"{RATIO_ENGINE_VER!r} -- rerun the backfill (RUNBOOK Procedures (Phase 999.1))"
    )
