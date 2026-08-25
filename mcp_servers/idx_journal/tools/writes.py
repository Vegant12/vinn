"""mcp_servers/idx_journal/tools/writes.py -- JRNL-02..06, INT-02.

JRNL-05 is enforced HERE, structurally: `rating` and `conviction` are not declared on
UpdatePositionPatch at all, and ConfigDict(extra="forbid") turns an attempt to pass them into a
ValidationError before a single line of tool code executes (D-13: "the guarantee lives in the
type system, not a runtime branch"). commit_decision() in this same module (plan 08-08) is the
only tool that declares those two fields, which is what makes "no unlogged rated calls" a
property of the API surface rather than of an if-statement someone could later delete.

Every write in this module goes through engine.journal.cas.write_with_cas (lock, then CAS
re-check inside the lock, then commit) and through engine.journal.frontmatter_io.write_thesis_file
(the single sanctioned frontmatter writer, on which STATE-05's one-line-diff property depends).
There is no second git path and no second frontmatter writer here.

CRITICAL: never print() in this package -- stdout is the JSON-RPC protocol stream.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from engine.schema.position import Price

# ---------------------------------------------------------------------------
# Task 1: UpdatePositionPatch -- JRNL-05's guarantee in the type system (D-13)
# ---------------------------------------------------------------------------


class UpdatePositionPatch(BaseModel):
    """The editable surface of a position, MINUS the rated call.

    Deliberately absent, each for a stated reason:
      rating, conviction   -- JRNL-05/D-13. Only commit_decision() may touch these, because a
                              rating change without its prediction row is an unlogged call.
      ticker, security_id  -- STATE-08: the internal security id is immutable, and the display
                              ticker changes only through a documented lifecycle procedure.
      first_covered        -- historical fact; changing it would rewrite when coverage started.
      status               -- HOLDING -> SOLD is STATE-11's lifecycle transition and needs its
                              own transactional tool (five exit fields must land together). No
                              Phase-8 requirement asks for it; it is deferred, not forgotten.
      adtv20_idr           -- computed from the indicators table (engine/risk/engine.py's
                              _fetch_adtv comment: this frontmatter field has no write path).
      exit_date, exit_reason, final_return_pct, thesis_outcome, lessons_learned
                           -- STATE-11 exit fields, part of the deferred status transition.

    Every field is optional and defaults to None meaning "leave unchanged". Clearing a field back
    to null is NOT supported in v1 -- no requirement asks for it, and a null-means-both-things
    patch is how a stop loss gets silently erased. Recorded in RUNBOOK's known-limits register.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    sector: str | None = None
    last_reviewed: dt.date | None = None
    model_version: str | None = None
    thesis_status: Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] | None = None
    analyst_coverage: Literal["NONE", "THIN", "BROAD"] | None = None
    horizon_days: Annotated[int, Field(ge=1)] | None = None
    horizon_label: str | None = None
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None
    stop: Price | None = None
    targets: list[Price] | None = None
    position_cap_pct: Annotated[float, Field(gt=0, le=100)] | None = None
    current_weight_pct: Annotated[float, Field(ge=0, le=100)] | None = None
    flags: list[str] | None = None
    invalidators: Annotated[list[str], Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def _coherent_patch(self) -> UpdatePositionPatch:
        if not self.model_fields_set:
            raise ValueError("an empty patch changes nothing; supply at least one field")
        if self.targets is not None and self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.buy_zone is not None and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.fv_updated is not None and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value in the same patch")
        # NOTE: `stop` must sit below `buy_zone[0]`, but a patch may set only one of them
        # (the other coming from the file already on disk), so that cross-field rule cannot
        # be checked here. It is checked AFTER the merge, against the full merged frontmatter
        # through PositionAdapter, in update_position() (Task 2, plan 08-07).
        return self

    def set_fields(self) -> dict[str, object]:
        """Only the keys the caller actually supplied -- defaults are not an edit."""
        return {k: getattr(self, k) for k in self.model_fields_set}
