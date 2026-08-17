"""engine/triggers/mutes.py -- TRIG-07. Load `policy/muted_triggers.yml` and look up whether a
given (ticker, trigger_id, day) is currently muted.

Mirrors `engine/etl/auto_rejection.py`'s load_regimes / regime_for_date shape: a load function
that does I/O and validation, and a pure lookup function that does neither.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from ruamel.yaml import YAML

from engine.schema.mute import Mute, MuteFileAdapter
from engine.schema.trigger import ALWAYS_ESCALATING

DEFAULT_PATH = Path("policy/muted_triggers.yml")


def load_mutes(path: Path | None = None) -> tuple[Mute, ...]:
    """Load and validate policy/muted_triggers.yml. YAML(typ="safe") -- the engine only READS
    this file, so the round-trip loader used by engine/journal/frontmatter_io.py is not needed
    and not used. Returns mutes ordered by (ticker, trigger_id, added)."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="safe")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    parsed = MuteFileAdapter.validate_python(raw)
    return tuple(
        sorted(parsed.mutes, key=lambda mute: (mute.ticker, mute.trigger_id, mute.added))
    )


def is_muted(mutes: tuple[Mute, ...], *, ticker: str, trigger_id: str, day: dt.date) -> bool:
    """Pure lookup over the already-loaded tuple plus a date -- no I/O, mirroring
    engine/etl/auto_rejection.py::regime_for_date.

    True iff some mute names this exact (ticker, trigger_id) pair AND
    `m.added <= day <= m.expiry`. Both boundary days are inclusive: `added` and `expiry` are days
    on which the mute is in force -- a mute with `expiry: 2026-11-17` is still in force ON
    2026-11-17 and stops being in force the following day, with no file edit required. Unlike
    regime_for_date, a no-match returns False rather than raising: "no mute exists" genuinely
    means "not muted," which is knowable, not unknowable.

    Always-escalating rule ids can never reach a True result -- engine/schema/mute.py rejects
    them at load time, so no mute naming one can exist in the loaded tuple. This function
    additionally asserts that invariant rather than assuming it, so a future caller that builds
    a Mute tuple by hand (a test, a fixture) cannot route around the hard rule.
    """
    # Belt-and-suspenders on top of the load-time rejection in Mute._coherent (blueprint 7.2 HARD
    # RULE, D-09): even a hand-built Mute tuple (e.g. via model_construct, bypassing validation)
    # can never suppress an always-escalating trigger through this function.
    if trigger_id in ALWAYS_ESCALATING:
        return False

    return any(
        mute.ticker == ticker and mute.trigger_id == trigger_id and mute.added <= day <= mute.expiry
        for mute in mutes
    )
