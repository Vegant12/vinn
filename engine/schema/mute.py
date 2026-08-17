"""engine/schema/mute.py -- TRIG-07. A trigger can be suppressed for a named ticker, for a
bounded window, and never for a rule that always escalates.

D-08: a mute is a POLICY decision, not derived data. It lives in a git-diffable
operator-authored YAML file (`policy/muted_triggers.yml`), beside
`policy/auto_rejection_regimes.yml`, rather than in a database table -- the diff history on
`policy/` carries who muted what and why, exactly the way it carries auto-rejection regime
changes.

D-09 / blueprint 7.2 HARD RULE: `T_VALUE_DRY`, `T_STOP`, `T_FLAG` and `T_AUTO_REJECT` --
`engine.schema.trigger.ALWAYS_ESCALATING` -- bypass any suppression logic by design and can
never be named in a mute. That frozenset is imported here, not re-declared, so there is exactly
one place in the codebase this list is written down (engine/schema/trigger.py).

TRIG-07 also forbids a PERMANENT mute: `expiry` is a required field with no default, and must
be strictly after `added`. A fired-but-muted trigger is still recorded in the `triggers` table
with `muted = TRUE` (engine/schema/trigger.py::TriggerRow) -- a mute suppresses the *action*,
not the *record*.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from engine.schema.trigger import ALWAYS_ESCALATING, TriggerId


class Mute(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    trigger_id: TriggerId  # Literal-typed: an unknown rule id is a load-time error, not a mute
    # that silently matches nothing
    added: dt.date
    expiry: dt.date
    reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent(self) -> Mute:
        if self.trigger_id in ALWAYS_ESCALATING:
            raise ValueError(
                f"{self.trigger_id!r} always-escalates and cannot be muted (blueprint 7.2 HARD "
                "RULE, D-09): these bypass any suppression logic by design"
            )
        if self.expiry <= self.added:
            raise ValueError(
                f"mute on {self.ticker} {self.trigger_id}: expiry ({self.expiry}) must be "
                f"after added ({self.added}) -- TRIG-07 forbids a permanent mute"
            )
        return self


class MuteFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    # An EMPTY list is legal -- "nothing is muted" is the normal state. This is a deliberate
    # divergence from RegimeFile.regimes (which requires min_length=1): an empty
    # policy/muted_triggers.yml is the expected steady state, not a misconfiguration.
    mutes: tuple[Mute, ...] = ()

    @model_validator(mode="after")
    def _no_duplicate_active_windows(self) -> MuteFile:
        # Two mutes on the same (ticker, trigger_id) whose [added, expiry] windows overlap make
        # the effective expiry ambiguous and are how a "temporary" mute quietly becomes
        # permanent by chaining. Reject at load, mirroring RegimeFile._no_overlap.
        by_key: dict[tuple[str, str], list[Mute]] = {}
        for mute in self.mutes:
            by_key.setdefault((mute.ticker, mute.trigger_id), []).append(mute)
        for (ticker, trigger_id), group in by_key.items():
            ordered = sorted(group, key=lambda mute: mute.added)
            for index, mute in enumerate(ordered[:-1]):
                following = ordered[index + 1]
                if mute.expiry >= following.added:
                    raise ValueError(
                        f"overlapping mutes for ({ticker!r}, {trigger_id!r}): a mute added "
                        f"{mute.added} runs through {mute.expiry}, but another mute on the "
                        f"same pair is added {following.added} -- windows must not overlap "
                        "(a mute cannot be chained into an effectively permanent suppression)"
                    )
        return self


MuteFileAdapter: TypeAdapter[MuteFile] = TypeAdapter(MuteFile)
