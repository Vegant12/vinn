"""Phone push transport, D-07 record guard and probe CLI (Phase 26 plan 04)."""
from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from engine.delivery import push as P
from engine.delivery.record import DEFAULT_RECORD, channel_enabled, load_channel_record

TOPIC = "tOpIc-SECRET-0123456789abcdef"
TOKEN = "123456:BOT-SECRET-TOKEN"
CHAT = "987654321"


def _settings(channel: str = "ntfy") -> SimpleNamespace:
    return SimpleNamespace(
        push_channel=channel,
        ntfy_topic=SecretStr(TOPIC),
        telegram_bot_token=SecretStr(TOKEN),
        telegram_chat_id=SecretStr(CHAT),
    )


def _record_file(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "rec.md"
    p.write_text(f"preamble\n\n```yaml\n{body}\n```\n", encoding="utf-8")
    return p


GOOD = """chosen_channel: ntfy
probes:
  - {day: "2026-10-14", channel: ntfy, pass: true}
  - {day: "2026-10-15", channel: ntfy, pass: true}
"""


class _Resp:
    def __init__(self, status: int) -> None:
        self.status_code = status


def test_ntfy_request_shape() -> None:
    url, body = P.build_ntfy_request(P.PhonePush("T", "B", "https://x/y", "high"), "tp")
    assert url == "https://ntfy.sh/"
    assert body == {
        "topic": "tp", "title": "T", "message": "B", "click": "https://x/y", "priority": "high"
    }


def test_telegram_request_shape() -> None:
    url, body = P.build_telegram_request(P.PhonePush("T", "B", "https://x/y"), "tok", "42")
    assert url == "https://api.telegram.org/bottok/sendMessage"
    assert body == {"chat_id": "42", "text": "T\nB\nhttps://x/y", "disable_web_page_preview": True}


def test_telegram_request_without_link() -> None:
    _, body = P.build_telegram_request(P.PhonePush("T", "B", None), "tok", "42")
    assert body["text"] == "T\nB"


def test_send_no_http_when_guard_unmet() -> None:
    calls: list[object] = []
    ok = P.send(
        P.PhonePush("T", "B"), settings=_settings(),
        post=lambda *a, **k: calls.append(1), record_path=DEFAULT_RECORD,
    )
    assert ok is False and calls == []


def test_send_none_channel(tmp_path: Path) -> None:
    calls: list[object] = []
    rec = _record_file(tmp_path, GOOD)
    assert P.send(P.PhonePush("T", "B"), settings=_settings("none"),
                  post=lambda *a, **k: calls.append(1), record_path=rec) is False
    assert calls == []


def test_send_success_one_post(tmp_path: Path) -> None:
    calls: list[tuple[str, dict]] = []

    def post(url: str, **kw: object) -> _Resp:
        calls.append((url, kw))
        return _Resp(200)

    rec = _record_file(tmp_path, GOOD)
    assert P.send(P.PhonePush("T", "B"), settings=_settings(), post=post, record_path=rec)
    assert len(calls) == 1 and calls[0][1]["timeout"] == 10


def test_send_retries_once_then_false(tmp_path: Path) -> None:
    n = {"c": 0}

    def post(url: str, **kw: object) -> _Resp:
        n["c"] += 1
        return _Resp(500)

    rec = _record_file(tmp_path, GOOD)
    assert P.send(P.PhonePush("T", "B"), settings=_settings(), post=post, record_path=rec) is False
    assert n["c"] == 2


def test_send_never_raises(tmp_path: Path) -> None:
    def post(url: str, **kw: object) -> _Resp:
        raise RuntimeError(f"boom {url}")

    rec = _record_file(tmp_path, GOOD)
    assert P.send(P.PhonePush("T", "B"), settings=_settings(), post=post, record_path=rec) is False


def test_logs_never_contain_secrets(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    def post(url: str, **kw: object) -> _Resp:
        raise RuntimeError(f"fail {url} {kw}")

    caplog.set_level(logging.DEBUG)
    rec = _record_file(tmp_path, GOOD)
    P.send(P.PhonePush("T", "B"), settings=_settings(), post=post, record_path=rec)
    tg = _record_file(tmp_path, GOOD.replace("ntfy", "telegram"))
    P.send(P.PhonePush("T", "B"), settings=_settings("telegram"), post=post, record_path=tg)
    P.send_raw(P.PhonePush("T", "B"), "ntfy", _settings(), post=post)
    text = caplog.text
    assert TOPIC not in text and TOKEN not in text and CHAT not in text


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (GOOD, True),
        ("chosen_channel: null\nprobes: []", False),
        ("chosen_channel: telegram\nprobes: []", False),
        ("chosen_channel: ntfy\nprobes:\n"
         "  - {day: '2026-10-14', channel: ntfy, pass: true}", False),
        ("chosen_channel: ntfy\nprobes:\n  - {day: '2026-10-14', channel: ntfy, pass: true}\n"
         "  - {day: '2026-10-14', channel: ntfy, pass: true}", False),
        ("chosen_channel: ntfy\nprobes:\n  - {day: '2026-10-14', channel: ntfy, pass: true}\n"
         "  - {day: '2026-10-15', channel: ntfy, pass: false}", False),
        ("chosen_channel: [unclosed", False),
    ],
)
def test_guard_matrix(tmp_path: Path, body: str, expected: bool) -> None:
    rec = load_channel_record(_record_file(tmp_path, body))
    assert channel_enabled(_settings("ntfy"), rec) is expected


def test_guard_missing_file(tmp_path: Path) -> None:
    assert load_channel_record(tmp_path / "nope.md") == {}


def test_shipped_record_is_not_enabled() -> None:
    assert channel_enabled(_settings("ntfy"), load_channel_record(DEFAULT_RECORD)) is False


# --- probe CLI ----------------------------------------------------------------------------
import datetime as _dt  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402

_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("push_probe", _ROOT / "scripts" / "push_probe.py")
assert _spec and _spec.loader
pp = importlib.util.module_from_spec(_spec)
sys.modules["push_probe"] = pp
_spec.loader.exec_module(pp)


def _probe(argv: list[str], settings, posts: list, capsys):
    def post(url: str, **kw: object) -> _Resp:
        posts.append((url, kw))
        return _Resp(200)

    rc = pp.main(argv, post=post, settings=settings, sleep=lambda s: None,
                 now=lambda: _dt.datetime(2026, 10, 14, 1, 0, tzinfo=_dt.UTC))
    return rc, capsys.readouterr()


def test_probe_both_calls_both_channels_without_record(capsys) -> None:
    posts: list = []
    rc, out = _probe(["--channel", "both"], _settings("none"), posts, capsys)
    assert rc == 0 and len(posts) == 2
    lines = [json.loads(x) for x in out.out.strip().splitlines()]
    assert [x["channel"] for x in lines] == ["ntfy", "telegram"]
    assert set(lines[0]) == {"probe_id", "channel", "sent_at", "http_ok"}
    for _, kw in posts:
        blob = json.dumps(kw["json"])
        assert "VINN push probe" in blob and "BBCA" not in blob
    assert TOPIC not in out.out and TOKEN not in out.out and CHAT not in out.out


def test_probe_missing_credential(capsys) -> None:
    s = _settings()
    s.ntfy_topic = None
    posts: list = []
    rc, out = _probe(["--channel", "ntfy"], s, posts, capsys)
    assert rc == 1 and posts == [] and "ntfy_topic" in out.err
    assert TOKEN not in out.err and CHAT not in out.err


def test_probe_failure_exit_1(capsys) -> None:
    def post(url: str, **kw: object) -> _Resp:
        return _Resp(500)

    rc = pp.main(["--channel", "ntfy"], post=post, settings=_settings(), sleep=lambda s: None)
    assert rc == 1


def test_send_raw_only_used_by_probe() -> None:
    for name in ("notify_daily.py", "notify_weekly.py"):
        f = _ROOT / "scripts" / name
        if f.exists():
            assert "send_raw" not in f.read_text(encoding="utf-8")


# --- probe launchd job --------------------------------------------------------------------
import plistlib  # noqa: E402
import subprocess  # noqa: E402

_PLIST = _ROOT / "launchd" / "com.idxresearch.pushprobe.plist"
_WRAPPER = _ROOT / "scripts" / "run_push_probe.sh"


def test_probe_plist_lints() -> None:
    r = subprocess.run(["plutil", "-lint", str(_PLIST)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_probe_plist_five_weekdays() -> None:
    d = plistlib.loads(_PLIST.read_bytes())
    assert d["Label"] == "com.idxresearch.pushprobe"
    cal = d["StartCalendarInterval"]
    assert sorted(x["Weekday"] for x in cal) == [1, 2, 3, 4, 5]
    assert all(x["Hour"] == 20 and x["Minute"] == 5 for x in cal)
    assert d["RunAtLoad"] is False
    assert d["StandardOutPath"] == "__LOG_DIR__/push_probe.out.log"
    assert _PLIST.read_text(encoding="utf-8").count("<key>Weekday</key>") == 5


def test_probe_wrapper_runs_both_channels() -> None:
    import os

    assert "--channel both" in _WRAPPER.read_text(encoding="utf-8")
    assert os.access(_WRAPPER, os.X_OK)
