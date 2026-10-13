"""Phone push composition and dispatch inside notify_daily.main (DELIV-05)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from engine.delivery.push import PhonePush
from engine.ledger.run_log_store import RUN_LOG_PATH
from engine.tests.test_notify_daily import _row

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "notify_daily.py"
_spec = importlib.util.spec_from_file_location("notify_daily_phone", SCRIPT)
assert _spec and _spec.loader
nd = importlib.util.module_from_spec(_spec)
sys.modules["notify_daily_phone"] = nd
_spec.loader.exec_module(nd)

URL = "https://github.com/Vegant12/vinn/blob/main/reports/daily/2026-08-24.md"
ERR = ("risk: BBCA exploded at /Users/x/secret.py", "etl: TLKM failed")


def _phone(row):
    return nd.to_phone(nd.compose(row, brief_path=None), row, brief_url=URL)


def _seed(root: Path, row) -> None:
    store = root / RUN_LOG_PATH
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(row.model_dump_json() + "\n", encoding="utf-8")


def _run(root: Path, phone_send, runner=lambda argv: ""):
    return nd.main(
        ["--date", "2026-08-24", "--repo-root", str(root)],
        run=runner, ack=lambda a: 0, opener=lambda u: None, phone_send=phone_send,
    )


def test_skipped_has_no_phone() -> None:
    row = _row(status="SKIPPED", skip_reason="holiday", committed=False, commit_sha=None,
               tickers_covered=())
    assert _phone(row) is None


def test_action_day_push() -> None:
    row = _row(decisions=3)
    p = _phone(row)
    assert p is not None
    assert p.title == nd.compose(row, brief_path=None).title
    assert p.body == "3 to decide — tap to open, then Acknowledge."
    assert p.click_url is not None and p.click_url.endswith("reports/daily/2026-08-24.md")


@pytest.mark.parametrize("status", ["PARTIAL", "FAILED"])
def test_failure_body_is_count_only(status: str) -> None:
    extra = {"committed": False, "commit_sha": None} if status == "FAILED" else {}
    row = _row(status=status, errors=ERR, **extra)
    p = _phone(row)
    assert p is not None and p.body == "2 step(s) failed" and p.priority == "high"
    blob = " ".join(str(v) for v in (p.title, p.body, p.click_url))
    for bad in ("BBCA", "BBRI", "TLKM", "secret.py", "exploded"):
        assert bad not in blob


def test_quiet_day_default_off_and_on(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _row()
    assert _phone(row) is None
    monkeypatch.setattr(nd, "PHONE_PUSH_QUIET_DAYS", True)
    p = _phone(row)
    assert p is not None and p.click_url is None
    assert "2" not in p.body and "BBCA" not in p.body


def test_main_dispatches_phone_before_alerter(tmp_path: Path) -> None:
    _seed(tmp_path, _row(decisions=1))
    order: list[str] = []
    rc = _run(tmp_path, lambda p: order.append("phone") or True,
              lambda argv: order.append("alerter") or "")
    assert rc == 0 and order == ["phone", "alerter"]


def test_phone_failure_is_harmless(tmp_path: Path) -> None:
    _seed(tmp_path, _row(decisions=1))
    acked: list[object] = []
    ran: list[object] = []

    def boom(p: PhonePush) -> bool:
        raise RuntimeError("secret-topic")

    rc = nd.main(
        ["--date", "2026-08-24", "--repo-root", str(tmp_path)],
        run=lambda a: ran.append(a) or nd.ACK_ACTION,
        ack=lambda a: acked.append(a) or 0, opener=lambda u: None, phone_send=boom,
    )
    assert rc == 0 and ran and acked


def test_alerter_missing_still_pushes(tmp_path: Path) -> None:
    _seed(tmp_path, _row(decisions=1))
    sent: list[PhonePush] = []

    def missing(argv: list[str]) -> str:
        raise FileNotFoundError

    assert _run(tmp_path, lambda p: sent.append(p) or True, missing) == 0
    assert len(sent) == 1


def test_compose_golden() -> None:
    n = nd.compose(_row(decisions=2), brief_path=None)
    assert n.title == "IDX Brief 2026-08-24 — ACTION REQUIRED (2)"
    assert n.message == "2 to decide — tap to open, then Acknowledge."
    q = nd.compose(_row(), brief_path=None)
    assert q.message == "2 tickers covered. No triggers, no risk breaches. Nothing to do."
