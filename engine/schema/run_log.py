"""engine/schema/run_log.py -- OPS-02's structured run record.

`ledger/run_log.jsonl` is this schema's only home. A run's status, timing, tickers covered and
token usage are recorded as structured, schema-validated data here -- never inferred from the
brief markdown (07-RESEARCH.md Pitfall 5 proves a brief file can exist when everything downstream
of trigger evaluation failed).

`ack_at` is the single mutate-once field (DELIV-04): once a run row is written, only `ack_at` may
ever change, and only once, from `null` to a timestamp -- mirroring `PredictionRow`'s six graded
fields (engine/schema/prediction.py) rather than `OverrideEntry`'s no-mutation rule
(engine/schema/override.py). That is why this model, like `PredictionRow`, carries no
`frozen=True` in its `ConfigDict`.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

RunStatus = Literal["OK", "PARTIAL", "FAILED", "SKIPPED"]
RUN_STATUSES: tuple[RunStatus, ...] = get_args(RunStatus)


class RunLogRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    date: dt.date                                  # the WIB trading date this run covers
    started_at: dt.datetime                        # tz-aware, Asia/Jakarta
    finished_at: dt.datetime                       # tz-aware, Asia/Jakarta
    duration_s: Annotated[float, Field(ge=0)]
    status: RunStatus
    skip_reason: str | None = None
    tickers_covered: tuple[str, ...] = ()
    quiet: bool = False
    decisions: Annotated[int, Field(ge=0)] = 0
    blocking_gap: bool = False
    graded: Annotated[int, Field(ge=0)] = 0
    token_usage: Annotated[int, Field(ge=0)] = 0
    committed: bool = False
    commit_sha: str | None = None
    errors: tuple[str, ...] = ()
    ack_at: dt.datetime | None = None

    @model_validator(mode="after")
    def _coherent(self) -> RunLogRow:
        for field_name, value in (
            ("started_at", self.started_at),
            ("finished_at", self.finished_at),
            ("ack_at", self.ack_at),
        ):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(
                    f"{field_name} must be timezone-aware (Asia/Jakarta); a naive timestamp "
                    "makes the WIB-date watchdog comparison unsound"
                )

        if self.finished_at < self.started_at:
            raise ValueError("finished_at cannot precede started_at")

        if self.status in ("PARTIAL", "FAILED") and not self.errors:
            raise ValueError(
                f"OPS-05: a {self.status} run must record at least one error string -- an "
                "unexplained partial run is indistinguishable from success"
            )

        if self.status == "SKIPPED" and not (self.skip_reason or "").strip():
            raise ValueError(
                "SKIPPED requires skip_reason naming why (e.g. 'not a trading day')"
            )

        if self.status != "SKIPPED" and self.skip_reason is not None:
            raise ValueError("skip_reason may only be set on a SKIPPED row")

        if self.ack_at is not None and self.ack_at < self.finished_at:
            raise ValueError("DELIV-04: ack_at cannot precede finished_at")

        return self


def run_status(*, skipped: bool, committed: bool, errors: Sequence[str]) -> RunStatus:
    """Derive OPS-02's status from DailyRunOutcome's own fields. Never parse the brief markdown
    to recover this (07-RESEARCH.md Pitfall 5): _degraded_brief_markdown proves a brief file can
    exist when everything downstream of trigger evaluation failed."""
    if skipped:
        return "SKIPPED"
    if errors and not committed:
        return "FAILED"
    if errors:
        return "PARTIAL"      # OPS-05: something landed, but a step broke -- as loud as FAILED
    return "OK"


RUN_LOG_COLUMNS: tuple[str, ...] = tuple(RunLogRow.model_fields)
RunLogRowAdapter: TypeAdapter[RunLogRow] = TypeAdapter(RunLogRow)
