"""Tests for engine/schema/routing.py and engine/analysis/routing.py -- PIPE-02/PIPE-03.

All offline: no network, no database. Uses tmp_path + inline YAML strings for edge cases,
plus the real committed `policy/routing.yml` for the file-level validation tests.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.schema.routing import RoutingFileAdapter

REAL_ROUTING_PATH = Path("policy/routing.yml")


# ---------------------------------------------------------------------------
# RoutingFile schema (PIPE-02, Task 1)
# ---------------------------------------------------------------------------


def test_routing_real_file_validates_against_schema() -> None:
    from ruamel.yaml import YAML

    yaml = YAML(typ="safe")
    with REAL_ROUTING_PATH.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    routing = RoutingFileAdapter.validate_python(raw)
    assert len(routing.routes) == 9
    assert routing.routes["Corporate"] == "A4"
    assert routing.routes["Hygiene"] == "no_analyst"


def test_schema_complete_validator_raises_on_missing_class() -> None:
    with pytest.raises(ValidationError, match="missing a row for"):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": {"Price": "A2"}})


def test_schema_rejects_unknown_trigger_class_key() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst", "Sentiment": "A2",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": routes})


@pytest.mark.parametrize("bad_analyst", ["A1", "A3", "R3"])
def test_schema_rejects_unknown_analyst_id(bad_analyst: str) -> None:
    routes = {
        "Price": bad_analyst, "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 1, "routes": routes})


def test_schema_rejects_schema_version_2() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python({"schema_version": 2, "routes": routes})


def test_schema_rejects_extra_top_level_key() -> None:
    routes = {
        "Price": "A2", "Volume": "A2", "Level": "A2", "Technical": "A2",
        "Corporate": "A4", "Macro": "A5", "Liquidity": "no_analyst", "Risk": "no_analyst",
        "Hygiene": "no_analyst",
    }
    with pytest.raises(ValidationError):
        RoutingFileAdapter.validate_python(
            {"schema_version": 1, "routes": routes, "extra_field": "nope"}
        )
