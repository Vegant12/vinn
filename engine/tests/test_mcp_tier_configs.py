"""Tests for `.claude/mcp-configs/{a-tier,r3,reflect}.json` -- T-09-01/T-09-02.

All offline: these load JSON from disk and compare dicts. No subprocess, no MCP server started.
"""
from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_CONFIGS_DIR = REPO_ROOT / ".claude" / "mcp-configs"
ROOT_MCP_JSON = REPO_ROOT / ".mcp.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_r3_config_omits_idx_data() -> None:
    """HARD RULE 2 (blueprint 8.2): an R-tier researcher may not introduce facts not cited
    from an A-tier artifact. r3.json must never load idx-data's tool schemas at all."""
    cfg = _load(MCP_CONFIGS_DIR / "r3.json")
    assert set(cfg["mcpServers"]) == {"idx-journal"}


def test_reflect_config_omits_idx_data() -> None:
    """Phase 18 (REFL-01): no market facts enter a lesson; idx-journal only."""
    cfg = _load(MCP_CONFIGS_DIR / "reflect.json")
    assert set(cfg["mcpServers"]) == {"idx-journal"}


def test_a_tier_config_has_both_servers() -> None:
    cfg = _load(MCP_CONFIGS_DIR / "a-tier.json")
    assert set(cfg["mcpServers"]) == {"idx-data", "idx-journal"}


def test_tier_configs_match_root_mcp_json_blocks() -> None:
    """A tier config must not drift into a different launch command than the one the operator
    actually uses -- every server block present in a tier config must equal the same-named
    block in the root `.mcp.json`."""
    root_cfg = _load(ROOT_MCP_JSON)
    for tier_file in ("a-tier.json", "r3.json", "reflect.json"):
        tier_cfg = _load(MCP_CONFIGS_DIR / tier_file)
        for server_name, server_block in tier_cfg["mcpServers"].items():
            assert server_block == root_cfg["mcpServers"][server_name], (
                f"{tier_file}::{server_name} does not match .mcp.json's block"
            )


def test_every_tier_config_server_is_stdio() -> None:
    """D-01 forbids introducing remote/OAuth transport in this phase."""
    for tier_file in ("a-tier.json", "r3.json", "reflect.json"):
        cfg = _load(MCP_CONFIGS_DIR / tier_file)
        for server_name, server_block in cfg["mcpServers"].items():
            assert server_block["type"] == "stdio", f"{tier_file}::{server_name} is not stdio"
