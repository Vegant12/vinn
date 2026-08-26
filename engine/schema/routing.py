"""engine/schema/routing.py -- PIPE-02. `policy/routing.yml`'s Pydantic schema: the
trigger-class -> analyst routing table.

This file exists so routing is *data a test can read*, not prose an LLM interprets
(ARCHITECTURE.md A7). `TriggerClass` is imported from `engine.schema.trigger` and never
re-declared, exactly as `engine/schema/mute.py` imports `ALWAYS_ESCALATING` rather than
re-listing it -- there must never be a second copy of the nine-value vocabulary in this
codebase.

D-05: `no_analyst` rows are explicit by design. A silently omitted `TriggerClass` key would be
indistinguishable from an oversight, so `RoutingFile._complete` treats a missing row -- even one
that "obviously" should route nowhere -- as a load-time `ValidationError` naming exactly which
class is missing.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, TypeAdapter, model_validator

from engine.schema.trigger import TriggerClass

# D-04: Phase 9 builds A2/A4/A5/R3 only. A1 (fundamentals) and A3 (flow) stay deferred to M4,
# and R3 is never a ROUTING target -- it runs once per triggered ticker after the analysts, so
# it has no row here. Adding "A1" to this Literal without building .claude/agents/a1.md would
# make routing.yml name an agent that does not exist.
AnalystId = Literal["A2", "A4", "A5", "no_analyst"]

DISPATCHING_ANALYSTS: frozenset[str] = frozenset({"A2", "A4", "A5"})


class RoutingFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    routes: Mapping[TriggerClass, AnalystId]

    @model_validator(mode="after")
    def _complete(self) -> RoutingFile:
        missing = set(get_args(TriggerClass)) - set(self.routes)
        if missing:
            raise ValueError(
                f"policy/routing.yml is missing a row for {sorted(missing)} -- PIPE-02 requires "
                "every trigger class to route explicitly, including to `no_analyst`; a missing "
                "row is indistinguishable from an oversight"
            )
        return self


RoutingFileAdapter: TypeAdapter[RoutingFile] = TypeAdapter(RoutingFile)
