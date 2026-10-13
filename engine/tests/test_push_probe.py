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
        ("chosen_channel: ntfy\nprobes:\n  - {day: '2026-10-14', channel: ntfy, pass: true}", False),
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
