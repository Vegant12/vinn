"""engine/compute/ratio_registry.py -- 999.1 / D-02. Loads policy/fundamental-ratios.yml.

Pure I/O plus validation: no arithmetic, no database, no network. Mirrors
engine/analysis/routing.py::load_routing, which mirrors engine/triggers/mutes.py::load_mutes --
one ruamel.yaml-based YAML-loading convention across the whole codebase, in safe mode.
The engine only ever READS this file; nothing in this project writes it.
"""
from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML

from engine.etl.financial_items import BANK_TICKERS
from engine.schema.fundamental_ratios import RatioDefinition, RatiosFile, RatiosFileAdapter, Sector

DEFAULT_PATH = Path("policy/fundamental-ratios.yml")


def load_fundamental_ratios(path: Path | None = None) -> RatiosFile:
    """I/O + validation, in ruamel's safe mode -- the engine only READS this file, mirroring
    engine/analysis/routing.py::load_routing."""
    target = path if path is not None else DEFAULT_PATH
    yaml = YAML(typ="safe")
    with target.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh)
    return RatiosFileAdapter.validate_python(raw)


def sector_of(ticker: str) -> Sector:
    """BANK for BBCA/BBRI, GENERAL for everything else -- resolved through
    engine.etl.financial_items.BANK_TICKERS so there is never a second copy of that
    membership test, exactly as items_for_ticker resolves it."""
    return "BANK" if ticker.strip().upper() in BANK_TICKERS else "GENERAL"


def ratios_for_sector(registry: RatiosFile, sector: Sector) -> tuple[RatioDefinition, ...]:
    """Pure lookup, no I/O -- mirrors engine/analysis/routing.py::analyst_for. A ratio
    declared 'ANY' applies to every sector."""
    return tuple(r for r in registry.ratios if r.sector in (sector, "ANY"))
