"""Channel-record guard (D-07): production phone dispatch is enabled only when the operator's
record file names a chosen channel with 2 passing probes on 2 distinct days, and
IDX_PUSH_CHANNEL equals that channel."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

DEFAULT_RECORD = (
    Path(__file__).resolve().parents[2]
    / ".planning/phases/26-mobile-push-delivery/26-PUSH-CHANNEL-RECORD.md"
)
_BLOCK = re.compile(r"```yaml\n(.*?)\n```", re.DOTALL)


def load_channel_record(path: Path = DEFAULT_RECORD) -> dict[str, Any]:
    """Parse the single fenced yaml block. Any problem -> empty dict (guard unmet)."""
    try:
        blocks = _BLOCK.findall(Path(path).read_text(encoding="utf-8"))
        if len(blocks) != 1:
            return {}
        data = yaml.safe_load(blocks[0])
    except Exception:  # noqa: BLE001 -- fail closed
        return {}
    return data if isinstance(data, dict) else {}


def channel_enabled(settings: Any, record: dict[str, Any]) -> bool:
    channel = getattr(settings, "push_channel", "none")
    if channel == "none" or record.get("chosen_channel") != channel:
        return False
    probes = record.get("probes")
    if not isinstance(probes, list):
        return False
    days = {
        str(p.get("day"))
        for p in probes
        if isinstance(p, dict) and p.get("channel") == channel and p.get("pass") is True
    }
    return len(days) >= 2
