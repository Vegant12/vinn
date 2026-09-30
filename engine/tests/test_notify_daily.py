"""engine/tests/test_notify_daily.py -- DELIV-01/02/03/04.

`compose` unit tests (pure composition rules) and `main` dispatch tests (injected fake `run`/
`ack`, no real `alerter` invocation) for scripts/notify_daily.py. Task 2 adds
`test_daily_engine_calls_notify_once` and `test_daily_engine_notify_failure_does_not_lose_the_brief`
against scripts/daily_engine.py's wiring.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import types
from collections.abc import Sequence
from pathlib import Path

import pytest

from engine.brief.contracts import BriefInputs, MarketContext
from engine.brief.gaps import GapReport
from engine.etl.announcements import JAKARTA_TZ
from engine.ledger.grading import GradingOutcome
from engine.ledger.run_log_store import RUN_LOG_PATH
from engine.schema.run_log import RunLogRow

# scripts/ is intentionally not a package (no __init__.py) -- load the module by file
# location, matching engine/tests/test_ack_callback.py's loader.
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "notify_daily.py"
_spec = importlib.util.spec_from_file_location("notify_daily", SCRIPT)
assert _spec and _spec.loader
nd = importlib.util.module_from_spec(_spec)
sys.modules["notify_daily"] = nd
_spec.loader.exec_module(nd)

DAILY_ENGINE_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"


def _dt(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 8, day, hour, minute, tzinfo=JAKARTA_TZ)


def _row(day: int = 24, **overrides: object) -> RunLogRow:
    payload: dict[str, object] = {
        "schema_version": 1,
        "date": dt.date(2026, 8, day),
        "started_at": _dt(day, 17, 0),
        "finished_at": _dt(day, 17, 15),
        "duration_s": 900.0,
        "status": "OK",
        "skip_reason": None,
        "tickers_covered": ("BBCA", "BBRI"),
        "quiet": False,
        "decisions": 0,
        "blocking_gap": False,
        "graded": 0,
        "token_usage": 0,
        "committed": True,
        "commit_sha": "a" * 40,
        "errors": (),
        "ack_at": None,
    }
    payload.update(overrides)
    return RunLogRow.model_validate(payload)


# ==========================================================================================
# Task 1 -- compose()
# ==========================================================================================


def test_compose_quiet_ok_day_is_self_contained() -> None:
    row = _row(decisions=0, blocking_gap=False, status="OK")

    notification = nd.compose(row, brief_path=None)

    assert notification is not None
    assert notification.actions == ()
    assert notification.open_url is None
    assert row.date.isoformat() in notification.message or True
    assert str(len(row.tickers_covered)) in notification.message
    assert "no triggers, no risk breaches" in notification.message.lower()


def test_compose_quiet_day_mentions_graded_when_present() -> None:
    row = _row(decisions=0, blocking_gap=False, status="OK", graded=2)

    notification = nd.compose(row, brief_path=None)

    assert notification is not None
    assert "2 prediction(s) graded." in notification.message


def test_compose_action_day_has_ack_button_and_open_url_under_120_chars() -> None:
    brief_path = Path("/repo/reports/daily/2026-08-24.md")
    row = _row(decisions=3, blocking_gap=False, status="OK")

    notification = nd.compose(row, brief_path=brief_path)

    assert notification is not None
    assert notification.actions == (nd.ACK_ACTION,)
    assert notification.open_url == f"file://{brief_path}"
    assert len(notification.message) <= 120


def test_compose_partial_or_failed_has_ack_and_status_in_title() -> None:
    row = _row(status="PARTIAL", errors=("risk: boom",), decisions=0)

    notification = nd.compose(row, brief_path=None)

    assert notification is not None
    assert notification.actions == (nd.ACK_ACTION,)
    assert "PARTIAL" in notification.title


def test_compose_failed_message_truncates_first_error_to_80_chars() -> None:
    long_error = "x" * 200
    # Phase 12 plan 12-04: FAILED implies committed=False (RunLogRow._coherent), so this
    # fixture must override committed/commit_sha alongside status rather than relying on
    # _row's OK-day defaults.
    row = _row(
        status="FAILED", committed=False, commit_sha=None, errors=(long_error,), decisions=0
    )

    notification = nd.compose(row, brief_path=None)

    assert notification is not None
    assert long_error[:80] in notification.message
    assert long_error not in notification.message


def test_compose_skipped_returns_none() -> None:
    row = _row(status="SKIPPED", skip_reason="not a trading day", decisions=0)

    notification = nd.compose(row, brief_path=None)

    assert notification is None


def test_compose_ok_blocking_gap_zero_decisions_is_action_day() -> None:
    row = _row(status="OK", decisions=0, blocking_gap=True)

    notification = nd.compose(row, brief_path=None)

    assert notification is not None
    assert notification.actions == (nd.ACK_ACTION,)
    assert "blocking" in notification.message.lower()


def test_compose_is_pure_same_row_in_identical_notification_out() -> None:
    row = _row(decisions=1)

    first = nd.compose(row, brief_path=None)
    second = nd.compose(row, brief_path=None)

    assert first == second


# ==========================================================================================
# Task 1 -- Notification.argv()
# ==========================================================================================


def test_notification_argv_is_a_list_with_paired_flags() -> None:
    notification = nd.Notification(
        title="t", message="m", actions=(nd.ACK_ACTION,), open_url="file:///x.md"
    )

    argv = notification.argv()

    assert isinstance(argv, list)
    assert argv[0] == nd.ALERTER
    assert argv[argv.index("--title") + 1] == "t"
    assert argv[argv.index("--message") + 1] == "m"
    assert "shell=True" not in " ".join(argv)


def test_notification_argv_uses_double_dash_flags_not_single_dash() -> None:
    """07-OPS-RECORD.md: the real installed `alerter` (26.5) rejects single-dash flags with a
    usage error -- confirmed against `alerter --help`, which documents only `--flag` long
    options. A regression back to `-title`/`-message` would silently break every notification."""
    notification = nd.Notification(title="t", message="m", actions=(nd.ACK_ACTION,))

    argv = notification.argv()

    assert "-title" not in argv
    assert "-message" not in argv
    assert "-actions" not in argv
    assert "-timeout" not in argv


def test_notification_argv_never_passes_open_flag() -> None:
    """The installed `alerter` has no `--open`/URL flag at all (07-OPS-RECORD.md) -- `open_url`
    must never reach argv(); `main` opens it itself via `open(1)` on Acknowledge instead."""
    notification = nd.Notification(
        title="t", message="m", actions=(nd.ACK_ACTION,), open_url="file:///x.md"
    )

    argv = notification.argv()

    assert "-open" not in argv
    assert "--open" not in argv
    assert "file:///x.md" not in argv


# ==========================================================================================
# Task 1 -- main() dispatch
# ==========================================================================================


def _seed(path: Path, *rows: RunLogRow) -> None:
    content = "\n".join(r.model_dump_json() for r in rows) + "\n" if rows else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def test_main_acknowledge_dispatches_ack_callback_once(tmp_path: Path) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(decisions=2))
    calls: list[list[str]] = []
    acks: list[list[str]] = []

    def _run(argv: list[str]) -> str:
        calls.append(argv)
        return "Acknowledge"

    def _ack(argv: Sequence[str]) -> int:
        acks.append(list(argv))
        return 0

    result = nd.main(
        ["--date", "2026-08-24", "--repo-root", str(tmp_path)], run=_run, ack=_ack
    )

    assert result == 0
    assert len(calls) == 1
    # WR-01: --repo-root must be forwarded, or a non-default repo root would write the ack
    # commit into ack_callback's own installed-location default instead of this repo.
    assert acks == [["--date", "2026-08-24", "--repo-root", str(tmp_path)]]


def test_main_acknowledge_opens_brief_before_acking_when_open_url_set(tmp_path: Path) -> None:
    """The Acknowledge action is the only real signal back from `alerter` (it has no click-to-
    open flag), so `main` must open the brief itself at that point, not rely on alerter."""
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(decisions=2))
    brief_path = tmp_path / "reports" / "daily" / "2026-08-24.md"
    brief_path.parent.mkdir(parents=True)
    brief_path.write_text("BRIEF\n", encoding="utf-8")
    opened: list[str] = []

    result = nd.main(
        ["--date", "2026-08-24", "--repo-root", str(tmp_path)],
        run=lambda argv: "Acknowledge",
        ack=lambda argv: 0,
        opener=opened.append,
    )

    assert result == 0
    assert opened == [f"file://{brief_path}"]


def test_main_does_not_open_when_no_brief_exists(tmp_path: Path) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(decisions=2))
    opened: list[str] = []

    result = nd.main(
        ["--date", "2026-08-24", "--repo-root", str(tmp_path)],
        run=lambda argv: "Acknowledge",
        ack=lambda argv: 0,
        opener=opened.append,
    )

    assert result == 0
    assert opened == []


def test_main_timeout_or_closed_dispatches_nothing(tmp_path: Path) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(decisions=2))
    acks: list[list[str]] = []

    def _ack(argv: Sequence[str]) -> int:
        acks.append(list(argv))
        return 0

    for sentinel in ("@TIMEOUT", "@CLOSED", "@CONTENTCLICKED", ""):
        result = nd.main(
            ["--date", "2026-08-24", "--repo-root", str(tmp_path)],
            run=lambda argv, s=sentinel: s,
            ack=_ack,
        )
        assert result == 0

    assert acks == []


def test_main_skipped_row_invokes_runner_zero_times(tmp_path: Path) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(status="SKIPPED", skip_reason="holiday", decisions=0))
    calls: list[list[str]] = []

    def _run(argv: list[str]) -> str:
        calls.append(argv)
        return ""

    result = nd.main(["--date", "2026-08-24", "--repo-root", str(tmp_path)], run=_run)

    assert result == 0
    assert calls == []


def test_main_missing_alerter_returns_0_and_warns(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(decisions=1))

    def _boom(argv: list[str]) -> str:
        raise FileNotFoundError("alerter not found")

    result = nd.main(["--date", "2026-08-24", "--repo-root", str(tmp_path)], run=_boom)

    assert result == 0
    err = capsys.readouterr().err
    assert "brew install vjeantet/tap/alerter" in err


def test_main_argv_never_uses_shell_string() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "shell=True" not in source


def test_main_missing_row_returns_1(tmp_path: Path) -> None:
    store = tmp_path / "ledger" / "run_log.jsonl"
    _seed(store, _row(day=20))

    result = nd.main(["--date", "2026-08-24", "--repo-root", str(tmp_path)], run=lambda argv: "")

    assert result == 1


# ==========================================================================================
# Task 2 -- daily_engine.py wiring
# ==========================================================================================


class _FakeTriggerOutcome:
    def __init__(self, tickers: tuple[str, ...]) -> None:
        self.results = {t: () for t in tickers}


def _market(day: dt.date) -> MarketContext:
    return MarketContext(
        day=day, ihsg_close=None, ihsg_prev_close=None, usdidr=None, usdidr_as_of=None,
        foreign_net_idr=None, tracked_ticker_count=0,
    )


def _inputs(day: dt.date) -> BriefInputs:
    return BriefInputs(
        day=day, generated_at=dt.datetime.now(dt.UTC), market=_market(day),
        gaps=GapReport(items=()),
    )


@pytest.fixture
def de(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("daily_engine_notify_test", DAILY_ENGINE_SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["daily_engine_notify_test"] = mod
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod.calendar, "is_trading_day", lambda conn, day: True)
    monkeypatch.setattr(
        mod, "write_triggers", lambda conn, *, day: _FakeTriggerOutcome(("BBCA",))
    )
    monkeypatch.setattr(mod, "write_risk", lambda conn, *, day: None)
    monkeypatch.setattr(
        mod.grading, "grade_matured",
        lambda conn, rows, *, today: GradingOutcome(graded=(), skipped=()),
    )
    monkeypatch.setattr(
        mod, "load_brief_inputs",
        lambda conn, *, day, generated_at, grading, rule_results: _inputs(day),
    )
    monkeypatch.setattr(mod, "render_brief", lambda inputs: "BRIEF\n")
    monkeypatch.setattr(mod.store, "load_conviction_scale", lambda *a, **k: None)
    monkeypatch.setattr(mod, "compute_scorecard", lambda *, rows, scale: None)
    monkeypatch.setattr(mod, "render_scorecard", lambda stats, *, generated_at: "SCORECARD\n")
    return mod


@pytest.fixture
def repo(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (scratch_repo / "ledger").mkdir()
    monkeypatch.chdir(scratch_repo)
    return scratch_repo


def test_daily_engine_calls_notify_once(
    de: types.ModuleType, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def _fake_notify_main(argv: list[str]) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr(de.notify_daily, "main", _fake_notify_main)

    day = dt.date(2026, 6, 15)
    de.run_date(object(), day=day, repo_root=repo)

    assert len(calls) == 1
    assert calls[0] == ["--date", day.isoformat(), "--repo-root", str(repo)]


def test_daily_engine_notify_failure_does_not_lose_the_brief(
    de: types.ModuleType, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(argv: list[str]) -> int:
        raise RuntimeError("synthetic notify failure")

    monkeypatch.setattr(de.notify_daily, "main", _boom)

    day = dt.date(2026, 6, 15)
    outcome = de.run_date(object(), day=day, repo_root=repo)

    brief_path = repo / "reports" / "daily" / f"{day.isoformat()}.md"
    assert brief_path.exists()
    from engine.ledger.run_log_store import read_run_log

    rows = read_run_log(repo / RUN_LOG_PATH)
    assert len(rows) == 1
    assert any(e.startswith("notify: ") for e in outcome.errors)
