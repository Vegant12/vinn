"""Weekend push composition, dispatch and launchd artifacts (DELIV-07)."""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.delivery.push import PhonePush, send

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "notify_weekly.py"
_spec = importlib.util.spec_from_file_location("notify_weekly_mod", SCRIPT)
assert _spec and _spec.loader
nw = importlib.util.module_from_spec(_spec)
sys.modules["notify_weekly_mod"] = nw
_spec.loader.exec_module(nw)

NOW = dt.datetime(2026, 10, 17, 1, 0, tzinfo=dt.UTC)
FRESH = '{"week_ending":"2026-10-16","digest_changed":true,"digest_headline":"Two theses moved",' \
        '"screener_status":"candidates","candidate_count":3}'


def _inp(changed: bool, status: str, n: int = 3):
    return nw.WeeklyPushInput(
        week_ending=dt.date(2026, 10, 16), digest_changed=changed,
        digest_headline="Two theses moved", screener_status=status, candidate_count=n,
    )


def _write(tmp: Path, text: str) -> None:
    p = tmp / "reports" / "weekly" / "push-input.json"
    p.parent.mkdir(parents=True)
    p.write_text(text, encoding="utf-8")


def _main(tmp: Path, send_fn):
    return nw.main(["--repo-root", str(tmp)], phone_send=send_fn, now=NOW)


def test_changed_and_candidates() -> None:
    p = nw.compose_weekly(_inp(True, "candidates"))
    assert p is not None
    assert p.title == "VINN weekly 2026-10-16"
    assert p.body == "Two theses moved. 3 screener candidate(s)"
    assert p.click_url.endswith("reports/weekly/2026-10-16.md")


def test_changed_nothing_qualified() -> None:
    p = nw.compose_weekly(_inp(True, "nothing_qualified", 0))
    assert p is not None and p.body == "Two theses moved"


def test_unchanged_candidates() -> None:
    p = nw.compose_weekly(_inp(False, "candidates"))
    assert p is not None and p.body == "3 screener candidate(s)"


def test_quiet_week_none() -> None:
    assert nw.compose_weekly(_inp(False, "nothing_qualified", 0)) is None


def test_headline_validation() -> None:
    with pytest.raises(ValueError):
        nw.WeeklyPushInput(week_ending=dt.date(2026, 10, 16), digest_changed=True,
                           digest_headline="a\nb", screener_status="candidates",
                           candidate_count=1)
    with pytest.raises(ValueError):
        nw.WeeklyPushInput(week_ending=dt.date(2026, 10, 16), digest_changed=True,
                           digest_headline="x" * 121, screener_status="candidates",
                           candidate_count=1)


def test_absent_file_rc0(tmp_path: Path) -> None:
    sent: list[PhonePush] = []
    assert _main(tmp_path, lambda p: sent.append(p) or True) == 0 and not sent


def test_malformed_rc0(tmp_path: Path) -> None:
    _write(tmp_path, '{"week_ending": "nope", "extra": 1}')
    sent: list[PhonePush] = []
    assert _main(tmp_path, lambda p: sent.append(p) or True) == 0 and not sent


def test_stale_rc0_no_send(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(tmp_path, FRESH.replace("2026-10-16", "2026-10-02"))
    sent: list[PhonePush] = []
    assert _main(tmp_path, lambda p: sent.append(p) or True) == 0
    assert not sent and "stale" in capsys.readouterr().out


def test_fresh_sends_once(tmp_path: Path) -> None:
    _write(tmp_path, FRESH)
    sent: list[PhonePush] = []
    assert _main(tmp_path, lambda p: sent.append(p) or True) == 0 and len(sent) == 1


def test_send_raising_rc0(tmp_path: Path) -> None:
    _write(tmp_path, FRESH)

    def boom(p: PhonePush) -> bool:
        raise RuntimeError("secret-topic")

    assert _main(tmp_path, boom) == 0


def test_module_never_references_send_raw() -> None:
    assert "send_raw" not in SCRIPT.read_text(encoding="utf-8").replace(
        "Never import send_raw", "")


def test_transport_guard_blocks_with_empty_record(tmp_path: Path) -> None:
    rec = tmp_path / "record.md"
    rec.write_text("```yaml\nchosen_channel: null\nprobes: []\n```\n", encoding="utf-8")
    calls: list[object] = []
    settings = SimpleNamespace(push_channel="ntfy", ntfy_topic="t")
    ok = send(PhonePush("t", "b"), settings=settings,
              post=lambda *a, **k: calls.append(1), record_path=rec)
    assert ok is False and not calls


# ---- launchd artifacts (Task 2) ----
PLIST = ROOT / "launchd" / "com.idxresearch.weeklypush.plist"
WRAPPER = ROOT / "scripts" / "run_weekly_push.sh"


@pytest.mark.skipif(shutil.which("plutil") is None, reason="plutil missing")
def test_plist_lints() -> None:
    r = subprocess.run(["plutil", "-lint", str(PLIST)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_plist_content() -> None:
    import plistlib

    text = PLIST.read_text(encoding="utf-8")
    data = plistlib.loads(text.encode())
    assert data["Label"] == "com.idxresearch.weeklypush"
    assert data["StartCalendarInterval"]["Weekday"] == 6
    for token in ("__REPO_ROOT__", "__UV_BIN_DIR__", "__LOG_DIR__"):
        assert token in text


def test_wrapper() -> None:
    assert os.access(WRAPPER, os.X_OK)
    text = WRAPPER.read_text(encoding="utf-8")
    assert "notify_weekly.py" in text and ".venv/bin/python" in text
