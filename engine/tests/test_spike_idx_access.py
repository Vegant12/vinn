"""engine/tests/test_spike_idx_access.py -- ACCESS-01/02/04 offline tests for Spike 1's runner.

No network access, no real sleeps. scripts/ is deliberately not a package (no __init__.py,
matching test_manual_disclosure_entry.py's precedent) -- the module under test is loaded by
file location.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from engine.ingest.result import Ok, StaleData

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "spike_idx_access.py"
_spec = importlib.util.spec_from_file_location("spike_idx_access", SCRIPT)
assert _spec and _spec.loader
# Typed Any: scripts/ is deliberately not a package, so this module's attributes (including
# the FETCHER_FACTORY/SLEEP seams the tests monkeypatch) are not statically known to mypy.
spike: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spike)


# ---------------------------------------------------------------------------
# candidate_dates
# ---------------------------------------------------------------------------


def test_candidate_dates_walks_backward_skipping_weekends() -> None:
    # 2026-08-10 is a Monday; walking back skips Sun 08-09 and Sat 08-08.
    dates = spike.candidate_dates(dt.date(2026, 8, 10), 5)
    assert dates == [
        dt.date(2026, 8, 10),
        dt.date(2026, 8, 7),
        dt.date(2026, 8, 6),
        dt.date(2026, 8, 5),
        dt.date(2026, 8, 4),
    ]


def test_candidate_dates_most_recent_first() -> None:
    dates = spike.candidate_dates(dt.date(2026, 8, 10), 3)
    assert dates[0] > dates[1] > dates[2]


# ---------------------------------------------------------------------------
# already_ok
# ---------------------------------------------------------------------------


def test_already_ok_only_returns_ok_dates(tmp_path: Path) -> None:
    log = tmp_path / "spike1-log.jsonl"
    log.write_text(
        json.dumps({"date": "20260807", "outcome": "ok"})
        + "\n"
        + json.dumps({"date": "20260806", "outcome": "challenge"})
        + "\n",
        encoding="utf-8",
    )
    assert spike.already_ok(log) == {"20260807"}


def test_already_ok_missing_file_returns_empty_set(tmp_path: Path) -> None:
    assert spike.already_ok(tmp_path / "does-not-exist.jsonl") == set()


# ---------------------------------------------------------------------------
# redact_challenge_body
# ---------------------------------------------------------------------------


def test_redact_challenge_body_masks_tokens() -> None:
    html = "<html>__cf_bm=AbC123.xyz; cf_chl_rc_tk=deadbeef</html>"
    redacted = spike.redact_challenge_body(html)
    assert "AbC123.xyz" not in redacted
    assert "deadbeef" not in redacted
    assert "REDACTED" in redacted


def test_redact_challenge_body_truncates() -> None:
    huge = "a" * (spike.CHALLENGE_BODY_MAX_CHARS + 1000)
    assert len(spike.redact_challenge_body(huge)) == spike.CHALLENGE_BODY_MAX_CHARS


# ---------------------------------------------------------------------------
# trim_summary_payload
# ---------------------------------------------------------------------------


def test_trim_summary_payload_keeps_first_n_records() -> None:
    payload = {"recordsTotal": 963, "data": [{"Code": f"T{i}"} for i in range(50)]}
    trimmed = spike.trim_summary_payload(payload, keep=20)
    assert len(trimmed["data"]) == 20
    assert trimmed["recordsTotal"] == 963
    assert "_fixture_note" in trimmed


def test_trim_summary_payload_unexpected_shape() -> None:
    trimmed = spike.trim_summary_payload(["not", "a", "dict"], keep=20)
    assert trimmed["_fixture_note"] == "unexpected payload shape"
    assert trimmed["raw"] == ["not", "a", "dict"]


# ---------------------------------------------------------------------------
# summarise / verdict
# ---------------------------------------------------------------------------


def test_summarise_counts_outcomes_and_streak() -> None:
    rows = [
        {"outcome": "ok"},
        {"outcome": "challenge"},
        {"outcome": "challenge"},
        {"outcome": "ok"},
        {"outcome": "hard_block"},
    ]
    summary = spike.summarise(rows)
    assert summary["total"] == 5
    assert summary["ok"] == 2
    assert summary["challenge"] == 2
    assert summary["hard_block"] == 1
    assert summary["http_error"] == 0
    assert summary["exhausted"] == 0
    assert summary["longest_consecutive_failure_streak"] == 2


def test_verdict_zero_ok_is_fail() -> None:
    assert spike.verdict({"ok": 0, "longest_consecutive_failure_streak": 0}) == "FAIL"


def test_verdict_under_threshold_passes() -> None:
    assert spike.verdict({"ok": 500, "longest_consecutive_failure_streak": 2}) == "PASS"


def test_verdict_at_threshold_fails() -> None:
    assert spike.verdict({"ok": 500, "longest_consecutive_failure_streak": 3}) == "FAIL"


# ---------------------------------------------------------------------------
# main() -- injected fetcher/sleep, --dry-run, no network, no real wall time
# ---------------------------------------------------------------------------


class ScriptedFetcher:
    """Stands in for a real Fetcher -- fetch_json returns pre-scripted results in order."""

    def __init__(self, results: list[Ok | StaleData]) -> None:
        self._results = list(results)
        self.calls = 0
        self.last_response_headers: dict[str, str] | None = None
        self.last_response_text: str | None = None

    def fetch_json(self, path: str, *, referer_page: str) -> Ok | StaleData:
        self.calls += 1
        result = self._results[min(self.calls - 1, len(self._results) - 1)]
        return result

    def fetch_text(self, path: str, *, referer_page: str) -> StaleData:
        raise AssertionError("not used")


@pytest.fixture(autouse=True)
def _restore_seams() -> Generator[None]:
    original_factory = spike.FETCHER_FACTORY
    original_sleep = spike.SLEEP
    yield
    spike.FETCHER_FACTORY = original_factory
    spike.SLEEP = original_sleep


def test_main_writes_rows_and_summary_paces_between_not_after(tmp_path: Path) -> None:
    fetcher = ScriptedFetcher([Ok(data={"a": 1}), Ok(data={"a": 2}), Ok(data={"a": 3})])
    sleeps: list[float] = []
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = sleeps.append

    log = tmp_path / "log.jsonl"
    fixtures = tmp_path / "fixtures"
    rc = spike.main(
        [
            "spike_idx_access.py",
            "--requests",
            "3",
            "--dry-run",
            "--log",
            str(log),
            "--fixtures-dir",
            str(fixtures),
        ]
    )

    assert rc == 0
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 4  # 3 request rows + 1 summary row
    data_rows = [json.loads(line) for line in lines[:3]]
    expected_keys = {"ts", "egress_label", "date", "outcome", "reason", "elapsed_s", "cf_ray_edge"}
    for row in data_rows:
        assert row["outcome"] == "ok"
        assert set(row) >= expected_keys
    summary_row = json.loads(lines[-1])
    assert summary_row["row_type"] == "summary"
    assert summary_row["verdict"] == "PASS"
    assert len(sleeps) == 2  # between requests, not after the last one


def test_main_dry_run_needs_no_env_file(tmp_path: Path) -> None:
    fetcher = ScriptedFetcher([Ok(data={"a": 1})])
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    rc = spike.main(
        [
            "spike_idx_access.py",
            "--requests",
            "1",
            "--dry-run",
            "--log",
            str(tmp_path / "log.jsonl"),
            "--fixtures-dir",
            str(tmp_path / "fixtures"),
        ]
    )
    assert rc == 0


def test_main_captures_fixtures_on_first_ok_and_first_challenge(tmp_path: Path) -> None:
    fetcher = ScriptedFetcher(
        [
            StaleData(feed="f", reason="cloudflare_challenge", retriable=False),
            Ok(data={"recordsTotal": 1, "data": [{"Code": "BBCA"}]}),
        ]
    )
    fetcher.last_response_text = "<html>Just a moment __cf_bm=SECRETVALUE</html>"
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    fixtures = tmp_path / "fixtures"
    spike.main(
        [
            "spike_idx_access.py",
            "--requests",
            "2",
            "--dry-run",
            "--log",
            str(tmp_path / "log.jsonl"),
            "--fixtures-dir",
            str(fixtures),
        ]
    )

    challenge_fixture = fixtures / spike.FIXTURE_CHALLENGE
    assert challenge_fixture.exists()
    assert "SECRETVALUE" not in challenge_fixture.read_text(encoding="utf-8")

    summary_fixture = fixtures / spike.FIXTURE_SUMMARY
    assert summary_fixture.exists()
    payload = json.loads(summary_fixture.read_text(encoding="utf-8"))
    assert payload["data"][0]["Code"] == "BBCA"


def test_main_resume_skips_already_ok_dates(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    today = dt.date.today()
    log.write_text(
        json.dumps({"date": today.isoformat(), "outcome": "ok"}) + "\n", encoding="utf-8"
    )

    fetcher = ScriptedFetcher([Ok(data={"a": 1})])
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    rc = spike.main(
        [
            "spike_idx_access.py",
            "--requests",
            "1",
            "--resume",
            "--dry-run",
            "--log",
            str(log),
            "--fixtures-dir",
            str(tmp_path / "fixtures"),
        ]
    )
    assert rc != 0  # nothing pending -> zero ok in this run -> FAIL verdict
    assert fetcher.calls == 0


def test_main_returns_130_on_keyboard_interrupt(tmp_path: Path) -> None:
    class _InterruptingFetcher(ScriptedFetcher):
        def fetch_json(self, path: str, *, referer_page: str) -> Ok | StaleData:
            raise KeyboardInterrupt

    fetcher = _InterruptingFetcher([Ok(data={"a": 1})])
    spike.FETCHER_FACTORY = lambda settings: fetcher
    spike.SLEEP = lambda _s: None

    rc = spike.main(
        [
            "spike_idx_access.py",
            "--requests",
            "2",
            "--dry-run",
            "--log",
            str(tmp_path / "log.jsonl"),
            "--fixtures-dir",
            str(tmp_path / "fixtures"),
        ]
    )
    assert rc == 130


def test_main_help_exits_zero_and_mentions_resume(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        spike.main(["spike_idx_access.py", "--help"])
    assert exc_info.value.code == 0
    assert "--resume" in capsys.readouterr().out
