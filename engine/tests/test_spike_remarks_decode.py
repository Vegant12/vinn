"""engine/tests/test_spike_remarks_decode.py -- offline tests for Spike 2's cross-validation
harness.

No network access, no real sleeps. scripts/ is deliberately not a package (matches
test_spike_idx_access.py's precedent) -- the module under test is loaded by file location.
"""
from __future__ import annotations

import importlib.util
import json
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from engine.ingest.remarks import decode_remarks
from engine.ingest.result import Ok, StaleData, TextOk

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "spike_remarks_decode.py"
_spec = importlib.util.spec_from_file_location("spike_remarks_decode", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package, so this module's attributes (including
# the FETCHER_FACTORY/SLEEP seams the tests monkeypatch) are not statically known to mypy.
spike: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spike)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "idx_stock_summary_sample.json"


def _load_fixture_records() -> list[dict[str, object]]:
    if FIXTURE.exists():
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        records: list[dict[str, object]] = payload["data"]
        return records
    # 02-05's fixture may not exist in every environment -- fall back to a small inline
    # literal so this test suite is green regardless of Spike 1's outcome (plan 02-06 Task 2).
    return [
        {"StockCode": "AADI", "Remarks": "--MO1SD0F10000A121------------"},
        {"StockCode": "AALI", "Remarks": "--MO113E100000D232------------"},
        {"StockCode": "ABBA", "Remarks": "--U-4100000000E614-E---------X"},
        {"StockCode": "ZZZZ", "Remarks": "-------------------------------"},
    ]


# ---------------------------------------------------------------------------
# tickers_on_page
# ---------------------------------------------------------------------------


def test_tickers_on_page_extracts_known_ticker() -> None:
    found = spike.tickers_on_page("<td>BBCA</td><td>Notasi: M</td>", {"BBCA"})
    assert found == {"BBCA"}


def test_tickers_on_page_ignores_words_not_in_known_codes() -> None:
    found = spike.tickers_on_page("<td>DATA</td><td>BBCA</td>", {"BBCA"})
    assert found == {"BBCA"}
    assert "DATA" not in found


# ---------------------------------------------------------------------------
# select_candidates
# ---------------------------------------------------------------------------


def test_select_candidates_caps_at_limit_and_orders_most_codes_first() -> None:
    records = _load_fixture_records()
    candidates = spike.select_candidates(records, limit=2)
    assert len(candidates) <= 2
    decoded_lengths = [
        len(decode_remarks(r.get("Remarks")).codes) for r in candidates
    ]
    assert decoded_lengths == sorted(decoded_lengths, reverse=True)


def test_select_candidates_excludes_records_with_no_codes() -> None:
    records = [{"StockCode": "ZZZZ", "Remarks": "-" * 30}]
    assert spike.select_candidates(records, limit=12) == []


def test_select_candidates_shortfall_returns_fewer_than_limit() -> None:
    records = [{"StockCode": "AADI", "Remarks": "--M--------------------------"}]
    candidates = spike.select_candidates(records, limit=12)
    assert len(candidates) == 1


# ---------------------------------------------------------------------------
# build_comparison_rows
# ---------------------------------------------------------------------------


def test_build_comparison_rows_has_seven_keys_per_row() -> None:
    records = [{"StockCode": "AADI", "Remarks": "--MO1SD0F10000A121------------"}]
    rows = spike.build_comparison_rows(records, {"AADI": "Main"}, {"AADI"})
    assert len(rows) == 1
    row = rows[0]
    expected_keys = {
        "ticker",
        "remarks_raw",
        "decoded_codes",
        "unmapped",
        "listing_board",
        "board_flags",
        "on_notasi_page",
    }
    assert set(row) == expected_keys
    assert row["ticker"] == "AADI"
    assert row["on_notasi_page"] == "YES"


def test_build_comparison_rows_unknown_when_page_tickers_is_none() -> None:
    records = [{"StockCode": "AADI", "Remarks": "--M--------------------------"}]
    rows = spike.build_comparison_rows(records, {}, None)
    assert rows[0]["on_notasi_page"] == "UNKNOWN"


def test_build_comparison_rows_watchlist_board_yields_full_call_auction_flag() -> None:
    records = [{"StockCode": "AADI", "Remarks": "--M--------------------------"}]
    rows = spike.build_comparison_rows(records, {"AADI": "Watchlist"}, set())
    assert rows[0]["board_flags"] == "FULL_CALL_AUCTION"


# ---------------------------------------------------------------------------
# render_comparison
# ---------------------------------------------------------------------------


def test_render_comparison_contains_all_seven_column_names_and_one_line_per_row() -> None:
    rows = [
        {
            "ticker": "AADI",
            "remarks_raw": "--M--------------------------",
            "decoded_codes": "M",
            "unmapped": "",
            "listing_board": "Main",
            "board_flags": "",
            "on_notasi_page": "YES",
        }
    ]
    markdown = spike.render_comparison(rows, {"run_date": "2026-08-11"})
    for column in spike.COLUMNS:
        assert column in markdown
    assert "AADI" in markdown
    assert "run_date" in markdown


# ---------------------------------------------------------------------------
# main() -- injected fetcher/sleep, --dry-run, no network, no real wall time
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    """Stands in for a real Fetcher -- fetch_json/fetch_text return pre-scripted results."""

    def __init__(
        self,
        json_results: list[Ok | StaleData],
        text_result: TextOk | StaleData,
    ) -> None:
        self._json_results = list(json_results)
        self._json_calls = 0
        self._text_result = text_result

    def fetch_json(self, path: str, *, referer_page: str) -> Ok | StaleData:
        result = self._json_results[min(self._json_calls, len(self._json_results) - 1)]
        self._json_calls += 1
        return result

    def fetch_text(self, path: str, *, referer_page: str) -> TextOk | StaleData:
        return self._text_result


_SUMMARY_PAYLOAD = {
    "recordsTotal": 2,
    "data": [
        {"StockCode": "AADI", "Remarks": "--MO1SD0F10000A121------------"},
        {"StockCode": "ZZZZ", "Remarks": "-" * 30},
    ],
}
_SECURITIES_PAYLOAD = {
    "recordsTotal": 1,
    "data": [{"Code": "AADI", "ListingBoard": "Main"}],
}


@pytest.fixture(autouse=True)
def _restore_seams() -> Generator[None]:
    original_factory = spike.FETCHER_FACTORY
    original_sleep = spike.SLEEP
    yield
    spike.FETCHER_FACTORY = original_factory
    spike.SLEEP = original_sleep


def test_main_dry_run_writes_comparison_and_returns_zero(tmp_path: Path) -> None:
    fetcher = ScriptedFetcher(
        json_results=[Ok(data=_SUMMARY_PAYLOAD), Ok(data=_SECURITIES_PAYLOAD)],
        text_result=TextOk(text="<html><table><tr>AADI notasi M</tr></table></html>"),
    )
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    out = tmp_path / "comparison.md"
    fixtures_dir = tmp_path / "fixtures"
    rc = spike.main(
        [
            "spike_remarks_decode.py",
            "--dry-run",
            "--limit",
            "5",
            "--out",
            str(out),
            "--fixtures-dir",
            str(fixtures_dir),
        ]
    )

    assert rc == 0
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "AADI" in content
    assert (fixtures_dir / spike.FIXTURE_NOTASI).exists()


def test_main_notasi_stale_data_writes_file_marks_unknown_and_returns_two(
    tmp_path: Path,
) -> None:
    fetcher = ScriptedFetcher(
        json_results=[Ok(data=_SUMMARY_PAYLOAD), Ok(data=_SECURITIES_PAYLOAD)],
        text_result=StaleData(feed="notasi", reason="cloudflare_challenge", retriable=True),
    )
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    out = tmp_path / "comparison.md"
    fixtures_dir = tmp_path / "fixtures"
    rc = spike.main(
        [
            "spike_remarks_decode.py",
            "--dry-run",
            "--limit",
            "5",
            "--out",
            str(out),
            "--fixtures-dir",
            str(fixtures_dir),
        ]
    )

    assert rc == 2
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "UNKNOWN" in content
    assert "cloudflare_challenge" in content
    assert not (fixtures_dir / spike.FIXTURE_NOTASI).exists()


def test_main_help_exits_zero_and_mentions_limit(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        spike.main(["spike_remarks_decode.py", "--help"])
    assert exc_info.value.code == 0
    assert "--limit" in capsys.readouterr().out
