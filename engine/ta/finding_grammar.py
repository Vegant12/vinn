"""Phase 25 / PIPE-20 (D-25-03, D-25-06): the grammar every TA finding obeys.

Dependency-free on purpose: imported by engine/ta/catalog.py (which renders rows) and
engine/schema/analysis_artifact.py (which enforces them on A2 findings).
"""

from __future__ import annotations

import re
from typing import Final

TA_LABEL_PREFIX: Final = "TA "
# mcp_servers/envelope.py SRC_TA must equal this (parity test in plan 25-03)
TA_SOURCE_PREFIX: Final = "computed:ta_engine"
# == engine/schema/analysis_artifact.py Finding.label max_length
TA_LABEL_MAX_LEN: Final = 120
TA_LABEL_RE: Final = re.compile(
    r"^TA (?:daily|weekly|monthly|all) [a-z_][a-z0-9_]*(?: [A-Za-z0-9_.#-]+){0,6}\Z"
)
TA_SCALAR_VALUE_RE: Final = re.compile(
    r"^(?:[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\d{4}-\d{2}-\d{2}|[A-Za-z][A-Za-z0-9_]*)\Z"
)


def ta_source(ta_engine_ver: str) -> str:
    return f"{TA_SOURCE_PREFIX}@{ta_engine_ver}"


def is_ta_label(label: str) -> bool:
    """WR-02: True for anything that READS as a TA label, canonical or not. Whitespace is
    collapsed and case folded before the prefix test, so " TA daily close" or "ta daily close"
    is a TA label -- and then fails TA_LABEL_RE / the A4-A5 ban instead of silently opting out
    of PIPE-20. Canonical form is enforced by TA_LABEL_RE, not here."""
    return " ".join(label.split()).casefold().startswith(TA_LABEL_PREFIX.casefold())
