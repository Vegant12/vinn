"""scripts/push_probe.py -- D-07 channel probe for the launchd job.

Sends a content-free test push per channel and prints one JSON line per channel; the launchd
out-log is the `sent_at` evidence. Bypasses the record guard on purpose (it is how the record
is earned) via `send_raw`, which production notify jobs must never import.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from collections.abc import Callable, Sequence
from typing import Any

from engine.delivery.push import PhonePush, send_raw

CRED_SETTINGS = {
    "ntfy": ("ntfy_topic",),
    "telegram": ("telegram_bot_token", "telegram_chat_id"),
}


def main(
    argv: Sequence[str],
    *,
    post: Callable[..., Any] | None = None,
    now: Callable[[], dt.datetime] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    settings: Any = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", required=True, choices=["ntfy", "telegram", "both"])
    parser.add_argument("--gap-s", type=float, default=5.0)
    args = parser.parse_args(list(argv))

    channels = ["ntfy", "telegram"] if args.channel == "both" else [args.channel]
    if settings is None:
        from engine.config import get_settings

        settings = get_settings()
    clock = now or (lambda: dt.datetime.now(dt.UTC))

    for ch in channels:
        missing = [n for n in CRED_SETTINGS[ch] if getattr(settings, n, None) is None]
        if missing:
            print(f"push_probe: missing setting(s): {', '.join(missing)}", file=sys.stderr)
            return 1

    code = 0
    for i, ch in enumerate(channels):
        if i:
            sleep(args.gap_s)
        probe_id = secrets.token_hex(4)
        sent_at = clock().astimezone(dt.UTC).isoformat()
        push = PhonePush("VINN push probe", f"sent_at={sent_at} id={probe_id}", None)
        kwargs = {"post": post} if post is not None else {}
        ok = send_raw(push, ch, settings, **kwargs)
        print(json.dumps({"probe_id": probe_id, "channel": ch, "sent_at": sent_at, "http_ok": ok}))
        if not ok:
            code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
