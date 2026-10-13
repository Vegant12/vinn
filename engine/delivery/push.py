"""Phone push transport (D-08: headline + link only). One side-effect module shared by the
daily, weekly and probe jobs. Never logs topic, token or chat id."""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from engine.delivery.record import DEFAULT_RECORD, channel_enabled, load_channel_record

log = logging.getLogger(__name__)

NTFY_URL = "https://ntfy.sh/"
TELEGRAM_URL_TEMPLATE = "https://api.telegram.org/bot{token}/sendMessage"
TIMEOUT_S = 10


@dataclass(frozen=True)
class PhonePush:
    title: str
    body: str
    click_url: str | None = None
    priority: str = "default"


def build_ntfy_request(push: PhonePush, topic: str) -> tuple[str, dict[str, Any]]:
    payload: dict[str, Any] = {
        "topic": topic,
        "title": push.title,
        "message": push.body,
        "priority": push.priority,
    }
    if push.click_url:
        payload["click"] = push.click_url
    return NTFY_URL, payload


def build_telegram_request(
    push: PhonePush, token: str, chat_id: str
) -> tuple[str, dict[str, Any]]:
    text = push.title + "\n" + push.body + (("\n" + push.click_url) if push.click_url else "")
    return TELEGRAM_URL_TEMPLATE.format(token=token), {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }


def _secret(value: Any) -> str | None:
    if value is None:
        return None
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)


def _request(push: PhonePush, channel: str, settings: Any) -> tuple[str, dict[str, Any]] | None:
    if channel == "ntfy":
        topic = _secret(settings.ntfy_topic)
        return build_ntfy_request(push, topic) if topic else None
    if channel == "telegram":
        token, chat = _secret(settings.telegram_bot_token), _secret(settings.telegram_chat_id)
        return build_telegram_request(push, token, chat) if token and chat else None
    return None


def _post_with_retry(
    url: str, payload: dict[str, Any], channel: str, post: Callable[..., Any]
) -> bool:
    for _attempt in range(2):
        try:
            resp = post(url, json=payload, timeout=TIMEOUT_S)
            status = int(resp.status_code)
            if 200 <= status < 300:
                return True
            log.warning("push via %s: HTTP %s", channel, status)
        except Exception as exc:  # noqa: BLE001 -- never raises; exc text may hold the URL
            log.warning("push via %s: transport error %s", channel, type(exc).__name__)
    return False


def send(
    push: PhonePush,
    *,
    settings: Any,
    post: Callable[..., Any] = httpx.post,
    record_path: Path = DEFAULT_RECORD,
) -> bool:
    """Production dispatch: False without any HTTP unless the D-07 record guard is met."""
    try:
        if not channel_enabled(settings, load_channel_record(record_path)):
            return False
        channel = settings.push_channel
        req = _request(push, channel, settings)
        if req is None:
            return False
        return _post_with_retry(req[0], req[1], channel, post)
    except Exception as exc:  # noqa: BLE001
        log.warning("push failed: %s", type(exc).__name__)
        return False


def send_raw(
    push: PhonePush, channel: str, settings: Any, post: Callable[..., Any] = httpx.post
) -> bool:
    """Guard-bypassing send. ONLY scripts/push_probe.py may use this (D-07)."""
    req = _request(push, channel, settings)
    if req is None:
        return False
    return _post_with_retry(req[0], req[1], channel, post)
