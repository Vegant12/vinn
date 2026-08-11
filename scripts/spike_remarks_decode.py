"""scripts/spike_remarks_decode.py -- Spike 2 (roadmap criterion 2). Cross-validate the decode.

Fetches three things through the SAME warmed curl_cffi session the rest of the system uses:
  1. TradingSummary/GetStockSummary        -> per-ticker `Remarks`
  2. StockData/GetSecuritiesStock          -> per-ticker `ListingBoard` (the FAIL-path fallback)
  3. /id/perusahaan-tercatat/notasi-khusus -> the official human-readable notation page

Item 3 is behind the SAME Cloudflare gate as items 1 and 2 (02-RESEARCH.md Pitfall 2, confirmed
403 on a plain request 2026-08-10) -- it must go through the Fetcher, never a plain HTTP client.

The page's HTML structure is an open question (02-RESEARCH.md Open Question 2), so this harness
does NOT try to parse a definitive ticker->codes mapping out of it. It saves the page, probes its
structure, and lays the decode side by side with page presence for the operator to judge. The
agreement call is the operator's -- that is why Spike 2 is a manual verification in
02-VALIDATION.md, not a pytest assertion.

Usage: uv run python scripts/spike_remarks_decode.py [--date YYYY-MM-DD] [--limit 12]
                                                     [--out PATH] [--fixtures-dir PATH]
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from engine.config import Settings, load_settings
from engine.ingest.idx_fetch import (
    NOTASI_KHUSUS_PATH,
    STOCK_SUMMARY_PATH,
    STOCK_SUMMARY_REFERER,
    CurlCffiFetcher,
    Fetcher,
    fetch_with_retry,
    pace,
)
from engine.ingest.remarks import decode_remarks, flags_from_listing_board
from engine.ingest.result import Ok, StaleData

REPO_ROOT = Path(__file__).resolve().parents[1]
SECURITIES_PATH = "/primary/StockData/GetSecuritiesStock?start=0&length=2000&language=en-us"
SECURITIES_REFERER = "/en/market-data/stocks-data/stock-list"
NOTASI_REFERER = "/id"
DEFAULT_OUT = Path(".planning/phases/02-idx-access-host-foundation/spike2-comparison.md")
DEFAULT_FIXTURES = Path("engine/tests/fixtures")
DEFAULT_LIMIT = 12          # SUMMARY.md Part 5: "a dozen known-flagged tickers"
FIXTURE_NOTASI = "notasi_khusus_page.html"
NOTASI_FIXTURE_MAX_CHARS = 300_000

TICKER_PATTERN = re.compile(r"\b[A-Z]{4}\b")

COLUMNS: tuple[str, ...] = (
    "ticker",
    "remarks_raw",
    "decoded_codes",
    "unmapped",
    "listing_board",
    "board_flags",
    "on_notasi_page",
)


def tickers_on_page(page_text: str, known_codes: set[str]) -> set[str]:
    # The intersection with `known_codes` (live StockCode values from GetStockSummary) is what
    # keeps a page word like "DATA" out -- a plain regex match alone would report every
    # four-consecutive-uppercase-letter English/Indonesian word on the page as a ticker.
    return set(TICKER_PATTERN.findall(page_text)) & known_codes


def select_candidates(
    records: list[dict[str, object]], limit: int = DEFAULT_LIMIT
) -> list[dict[str, object]]:
    """Records whose Remarks decodes to a non-empty codes set, most-codes-first, capped at
    `limit`. If fewer than `limit` qualify, the caller sees the shortfall via len(result)."""
    decorated: list[tuple[int, str, dict[str, object]]] = []
    for record in records:
        remarks = record.get("Remarks")
        decode = decode_remarks(remarks if isinstance(remarks, str) else None)
        if decode.codes:
            code = str(record.get("StockCode", ""))
            decorated.append((-len(decode.codes), code, record))
    decorated.sort(key=lambda item: (item[0], item[1]))
    return [record for _neg_len, _code, record in decorated[:limit]]


def build_comparison_rows(
    records: list[dict[str, object]],
    board_by_code: dict[str, str],
    page_tickers: set[str] | None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for record in records:
        code = str(record.get("StockCode", ""))
        remarks = record.get("Remarks")
        decode = decode_remarks(remarks if isinstance(remarks, str) else None)
        listing_board = board_by_code.get(code, "")
        board_flags = flags_from_listing_board(listing_board or None)
        # ACCESS-04-style degradation: if the page fetch itself was blocked, agreement is
        # unknowable, not "no" -- a blocked page must never render as a false disagreement.
        on_page = (
            "UNKNOWN"
            if page_tickers is None
            else ("YES" if code in page_tickers else "NO")
        )
        rows.append(
            {
                "ticker": code,
                "remarks_raw": decode.raw,
                "decoded_codes": ",".join(sorted(decode.codes)),
                "unmapped": ",".join(f"{idx}:{ch}" for idx, ch in decode.unmapped),
                "listing_board": listing_board,
                "board_flags": ",".join(sorted(board_flags)),
                "on_notasi_page": on_page,
            }
        )
    return rows


def render_comparison(rows: list[dict[str, object]], meta: dict[str, object]) -> str:
    lines = [
        "# Spike 2 -- Remarks decode vs official notasi khusus page",
        "",
        "## Metadata",
        "",
    ]
    for key, value in meta.items():
        lines.append(f"- **{key}**: {value}")
    lines.extend(
        [
            "",
            "## Comparison",
            "",
            "| " + " | ".join(COLUMNS) + " |",
            "|" + "|".join(["---"] * len(COLUMNS)) + "|",
        ]
    )
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(col, "")) for col in COLUMNS) + " |")
    lines.append("")
    return "\n".join(lines)


def _extract_records(data: object) -> list[dict[str, object]]:
    if isinstance(data, dict):
        rows = data.get("data")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def _board_by_code(securities_records: list[dict[str, object]]) -> dict[str, str]:
    board_by_code: dict[str, str] = {}
    for record in securities_records:
        code = record.get("Code")
        board = record.get("ListingBoard")
        if isinstance(code, str) and isinstance(board, str):
            board_by_code[code] = board
    return board_by_code


def _load_spike1_helpers() -> Any:
    # scripts/ is deliberately not a package (see plan 02-02) -- reuse redact_challenge_body
    # from the sibling Spike 1 script by loading it via file location instead of a normal
    # import, exactly as the test modules do (e.g. engine/tests/test_spike_idx_access.py).
    spec = importlib.util.spec_from_file_location(
        "spike_idx_access", REPO_ROOT / "scripts" / "spike_idx_access.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_notasi_fixture(fixtures_dir: Path, page_text: str) -> None:
    helpers = _load_spike1_helpers()
    redacted = helpers.redact_challenge_body(page_text)[:NOTASI_FIXTURE_MAX_CHARS]
    path = fixtures_dir / FIXTURE_NOTASI
    path.write_text(redacted, encoding="utf-8", newline="\n")


def _default_date() -> str:
    # Yesterday, not today: this may run before IDX publishes today's EOD summary (02-05
    # SUMMARY.md hit exactly this with an empty recordsTotal:0 payload on the current day).
    day = dt.date.today() - dt.timedelta(days=1)
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return day.strftime("%Y%m%d")


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. main() reads these through the module attribute, never a bound local, so a
# monkeypatch after import still takes effect.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="spike_remarks_decode.py",
        description=(
            "Spike 2 (roadmap criterion 2): cross-validate the Remarks decode against the "
            "official notasi khusus page. Per 02-RESEARCH.md Pitfall 2, the page is behind "
            "the same Cloudflare gate as the summary endpoint."
        ),
    )
    parser.add_argument(
        "--date", type=str, default=None, help="YYYYMMDD summary date (default: latest weekday)"
    )
    parser.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT, help="max tickers in the comparison table"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output markdown path")
    parser.add_argument(
        "--fixtures-dir", type=Path, default=DEFAULT_FIXTURES, help="captured fixture directory"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="offline/test mode -- use a placeholder egress label instead of loading .env",
    )
    return parser.parse_args(argv)


def _resolve_settings(dry_run: bool) -> Settings:
    if dry_run:
        return Settings(egress_label="dry-run")
    return load_settings()


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    settings = _resolve_settings(args.dry_run)
    date = args.date or _default_date()

    fetcher = FETCHER_FACTORY(settings)

    summary_path = f"{STOCK_SUMMARY_PATH}?length=-1&start=0&date={date}"
    summary_result = fetch_with_retry(
        fetcher, summary_path, referer_page=STOCK_SUMMARY_REFERER, feed="stock_summary"
    )
    if not isinstance(summary_result, Ok):
        print(f"stock summary fetch failed: {summary_result}")
        return 1
    records = _extract_records(summary_result.data)
    known_codes = {str(record.get("StockCode", "")) for record in records}

    pace(sleep=SLEEP)

    securities_result = fetch_with_retry(
        fetcher, SECURITIES_PATH, referer_page=SECURITIES_REFERER, feed="securities"
    )
    if not isinstance(securities_result, Ok):
        print(f"securities fetch failed: {securities_result}")
        return 1
    board_by_code = _board_by_code(_extract_records(securities_result.data))

    pace(sleep=SLEEP)

    notasi_result = fetcher.fetch_text(NOTASI_KHUSUS_PATH, referer_page=NOTASI_REFERER)

    notasi_meta: dict[str, object]
    if isinstance(notasi_result, StaleData):
        # ACCESS-04: a blocked page is a distinct, non-crashing outcome, never a raised error.
        page_tickers: set[str] | None = None
        notasi_meta = {
            "notasi_fetch_outcome": f"StaleData: {notasi_result.reason}",
            "notasi_page_bytes": 0,
            "notasi_table_count": 0,
            "notasi_tr_count": 0,
        }
        exit_code = 2
    else:
        page_text = notasi_result.text
        args.fixtures_dir.mkdir(parents=True, exist_ok=True)
        _write_notasi_fixture(args.fixtures_dir, page_text)
        page_tickers = tickers_on_page(page_text, known_codes)
        notasi_meta = {
            "notasi_fetch_outcome": "ok",
            "notasi_page_bytes": len(page_text),
            "notasi_table_count": page_text.count("<table"),
            "notasi_tr_count": page_text.count("<tr"),
        }
        exit_code = 0

    candidates = select_candidates(records, limit=args.limit)
    rows = build_comparison_rows(candidates, board_by_code, page_tickers)

    meta: dict[str, object] = {
        "run_date": dt.datetime.now(dt.UTC).isoformat(),
        "summary_date": date,
        "egress_label": settings.egress_label,
        **notasi_meta,
        "candidate_count": len(candidates),
        "requested_limit": args.limit,
    }
    if len(candidates) < args.limit:
        meta["shortfall"] = args.limit - len(candidates)

    markdown = render_comparison(rows, meta)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(markdown, encoding="utf-8", newline="\n")
    print(markdown)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
