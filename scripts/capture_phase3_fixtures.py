"""scripts/capture_phase3_fixtures.py -- Wave 0 fixture capture for Phase 3
(DATA-04/08/12/15). Fetches real IDX/BI/KSEI payloads this phase's parsers will be
tested against and writes GOV-02-safe fixtures into engine/tests/fixtures/.

Same discipline as scripts/spike_idx_access.py: resumable via a per-step JSONL log,
module-level factory/sleep seams the test suite monkeypatches (no network, no real
sleeps offline), and a fixture is never fabricated -- if a live capture fails, the step
is logged as "stale"/"not_found"/"error" and the fixture is simply not written.

Eight steps, each independently runnable via --only:
    ihsg_chart   GET /primary/helper/GetIndexChart (trailing 1Y window)      -- HttpxFetcher
    ihsg_month   GET /primary/DigitalStatistic/GetApiData (2021-09)          -- HttpxFetcher
    bi_usdidr    GET biwebservice getSubKursLokal3 (2-month window)          -- HttpxFetcher
    bi_rate      GET bi-rate.aspx (ASP.NET WebForms page)                    -- HttpxFetcher
    ksei         GET BalanceposEfek<date>.zip, filtered to 7 tracked tickers -- HttpxFetcher
    xbrl_bbca    GetFinancialReport BBCA audit -> inlineXBRL.zip member      -- CurlCffiFetcher
    xbrl_cbdk    GetFinancialReport CBDK tw3 -> instance.zip's instance.xbrl -- CurlCffiFetcher
    ca_ratio     GetAnnouncement search -> rights-issue PDF -> extracted text -- CurlCffiFetcher

HARD RULES enforced on every fixture write (GOV-02):
    - never write a .zip/.pdf/.xlsx into the repo -- archives/PDFs land in the gitignored
      settings.raw_data_dir; only extracted, truncated text/HTML/XML is committed.
    - every fixture is capped at FIXTURE_MAX_BYTES (900 KB, headroom under GOV-02's 1 MiB).
    - zip extraction rejects member names containing ".." or a leading "/" (zip-slip) and
      refuses any member whose declared ZipInfo.file_size exceeds MAX_ZIP_MEMBER_BYTES
      (zip-bomb) BEFORE reading it.

Usage: uv run python scripts/capture_phase3_fixtures.py [--only STEP] [--resume]
                                                          [--log PATH] [--dry-run]
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import sys
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from tenacity import Retrying

from engine.config import Settings, load_settings
from engine.ingest.httpx_fetch import (
    BytesOk,
    HttpxFetcher,
    default_httpx_retrying,
    pace_httpx,
)
from engine.ingest.idx_fetch import (
    REQUEST_TIMEOUT,
    CurlCffiFetcher,
    Fetcher,
    fetch_with_retry,
    pace,
)
from engine.ingest.result import Ok, StaleData, TextFetchResult, TextOk

REPO_ROOT = Path(__file__).resolve().parents[1]

FIXTURES_DIR = Path("engine/tests/fixtures")
DEFAULT_LOG = Path(".planning/phases/03-market-data-ingestion/fixture-capture-log.jsonl")

FIXTURE_MAX_BYTES = 900_000  # GOV-02's hard cap is 1 MiB (1_048_576); keep headroom
MAX_ZIP_MEMBER_BYTES = 50 * 1024 * 1024  # zip-bomb guard: refuse any member over 50 MiB
XBRL_ZIP_MAX_BYTES = 5 * 1024 * 1024
KSEI_MAX_ZIP_BYTES = 5 * 1024 * 1024
CA_RATIO_PDF_MAX_BYTES = 5 * 1024 * 1024

BI_BASE = "https://www.bi.go.id"
KSEI_BASE = "https://web.ksei.co.id"

TRACKED_TICKERS = ("BBCA", "BBRI", "CBDK", "PANI", "PTRO", "AMMN", "RAJA")  # D-01

STEP_ORDER = (
    "ihsg_chart",
    "ihsg_month",
    "bi_usdidr",
    "bi_rate",
    "ksei",
    "xbrl_bbca",
    "xbrl_cbdk",
    "ca_ratio",
)


# ---------------------------------------------------------------------------
# Generic helpers: capped fixture writes, zip-slip/zip-bomb-safe extraction
# ---------------------------------------------------------------------------


def _write_capped(
    path: Path,
    content: str,
    *,
    max_bytes: int = FIXTURE_MAX_BYTES,
    comment_open: str = "#",
    comment_close: str = "",
) -> tuple[bool, int]:
    """Writes `content`, truncating at a whole-line boundary if it exceeds max_bytes.
    Never truncates mid-line/mid-tag. Returns (truncated, bytes_written)."""
    encoded = content.encode("utf-8")
    if len(encoded) <= max_bytes:
        path.write_text(content, encoding="utf-8", newline="\n")
        return False, len(encoded)

    lines = content.splitlines(keepends=True)
    marker_template = (
        f"{comment_open} TRUNCATED by capture_phase3_fixtures.py: kept {{kept}} of "
        f"{len(encoded)} bytes{comment_close}\n"
    )
    budget = max_bytes - len(marker_template.format(kept=len(encoded)).encode("utf-8"))
    kept: list[str] = []
    total = 0
    for line in lines:
        line_len = len(line.encode("utf-8"))
        if total + line_len > budget:
            break
        kept.append(line)
        total += line_len
    marker = marker_template.format(kept=total)
    final = "".join(kept) + marker
    path.write_text(final, encoding="utf-8", newline="\n")
    return True, len(final.encode("utf-8"))


def _write_json_fixture(path: Path, payload: object, *, max_bytes: int = FIXTURE_MAX_BYTES) -> int:
    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    encoded = content.encode("utf-8")
    if len(encoded) > max_bytes:
        # Every JSON step below already trims its payload before calling this -- if this
        # fires, fail loud rather than emit truncated/invalid JSON.
        raise ValueError(f"{path}: {len(encoded)} bytes exceeds {max_bytes} after trimming")
    path.write_text(content, encoding="utf-8", newline="\n")
    return len(encoded)


def _write_bi_rate_html(
    path: Path, html: str, *, max_bytes: int = FIXTURE_MAX_BYTES
) -> tuple[bool, int]:
    """bi_rate specifically: plan 03-10 parses __VIEWSTATE/__VIEWSTATEGENERATOR/
    __EVENTVALIDATION hidden fields and __doPostBack( occurrences out of this page.
    These must survive truncation even if surrounding chrome is dropped."""
    encoded = html.encode("utf-8")
    if len(encoded) <= max_bytes:
        path.write_text(html, encoding="utf-8", newline="\n")
        return False, len(encoded)

    critical_markers = (
        "__VIEWSTATE",
        "__VIEWSTATEGENERATOR",
        "__EVENTVALIDATION",
        "__doPostBack(",
    )
    lines = html.splitlines(keepends=True)
    critical_lines = [ln for ln in lines if any(m in ln for m in critical_markers)]

    table_start = html.find("<table")
    table_end = html.find("</table>")
    table_chunk = (
        html[table_start : table_end + len("</table>")] if 0 <= table_start < table_end else ""
    )

    marker = (
        f"<!-- TRUNCATED by capture_phase3_fixtures.py: kept hidden fields + results "
        f"table of {len(encoded)} original bytes -->\n"
    )
    body = "".join(critical_lines) + "\n" + table_chunk + "\n"
    budget = max_bytes - len(marker.encode("utf-8"))
    body_bytes = body.encode("utf-8")
    if len(body_bytes) > budget:
        body_bytes = body_bytes[:budget]
        body = body_bytes.decode("utf-8", errors="ignore")
    final = body + marker
    path.write_text(final, encoding="utf-8", newline="\n")
    return True, len(final.encode("utf-8"))


def _truncate_xbrl_instance(
    xml_bytes: bytes, *, max_bytes: int = FIXTURE_MAX_BYTES
) -> tuple[bytes, bool]:
    """Keeps the XML well-formed by dropping only WHOLE top-level elements
    (context/unit/fact) and closing the root -- never truncates mid-tag. Uses the stdlib
    expat parser (bounded, non-backtracking) rather than lxml (not a project dependency
    until plan 03-11 adds it) or a hand-rolled scanner.

    03-11 fix: a real CBDK classic-instance filing lists its (often numerous, heavily
    dimensioned) <context> elements BEFORE any <idx-cor:.../idx-dei:...> fact elements.
    The original document-order truncation therefore produced a fixture consisting
    entirely of <context> elements and zero facts -- well-formed, but useless for
    testing extract_facts (silently empty, exactly the Pitfall-2 failure mode this
    module's own docstring warns against elsewhere). Fact elements (anything whose
    local name is not context/unit) are now prioritized into the byte budget first, with
    remaining budget filled by context/unit elements for contextRef realism."""
    if len(xml_bytes) <= max_bytes:
        return xml_bytes, False

    import xml.parsers.expat

    parser = xml.parsers.expat.ParserCreate()
    depth = 0
    children: list[tuple[int, str]] = []  # (start_offset, tag_name) for depth==2 elements
    root_close_start = len(xml_bytes)

    def start(name: str, _attrs: dict[str, str]) -> None:
        nonlocal depth
        depth += 1
        if depth == 2:
            children.append((parser.CurrentByteIndex, name))

    def end(_name: str) -> None:
        nonlocal depth, root_close_start
        if depth == 1:
            root_close_start = parser.CurrentByteIndex
        depth -= 1

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(xml_bytes, True)

    header_end = children[0][0] if children else root_close_start
    header = xml_bytes[:header_end]
    closing = xml_bytes[root_close_start:]
    marker = (
        f"<!-- TRUNCATED by capture_phase3_fixtures.py: kept N of {len(xml_bytes)} bytes, "
        f"whole top-level elements, facts prioritized over context/unit -->"
    ).encode()

    budget = max_bytes - len(header) - len(closing) - len(marker) - 2

    boundaries = [start for start, _ in children] + [root_close_start]
    spans = [(boundaries[i], boundaries[i + 1], children[i][1]) for i in range(len(children))]

    def localname(tag: str) -> str:
        return tag.rsplit(":", 1)[-1].rsplit("}", 1)[-1]

    structural = {"context", "unit"}
    fact_spans = [s for s in spans if localname(s[2]) not in structural]
    structural_spans = [s for s in spans if localname(s[2]) in structural]

    kept_spans: list[tuple[int, int]] = []
    used = 0
    for span_start, span_end, _tag in fact_spans + structural_spans:
        length = span_end - span_start
        if used + length > budget:
            continue
        kept_spans.append((span_start, span_end))
        used += length

    kept_spans.sort()
    body = b"".join(xml_bytes[s:e] for s, e in kept_spans)
    result = header + body + b"\n" + marker + b"\n" + closing
    return result, True


def _is_unsafe_member_name(name: str) -> bool:
    # Zip-slip guard: reject ".." path segments and leading "/" (absolute paths) BEFORE
    # any read.
    return ".." in name or name.startswith("/")


def _find_safe_member(zf: zipfile.ZipFile, *, suffix: str) -> str | None:
    for info in zf.infolist():
        if _is_unsafe_member_name(info.filename):
            continue
        if not info.filename.lower().endswith(suffix):
            continue
        if info.file_size > MAX_ZIP_MEMBER_BYTES:  # zip-bomb guard, checked before any read
            continue
        return info.filename
    return None


def _safe_read_member(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if _is_unsafe_member_name(info.filename):
        raise ValueError(f"unsafe zip member name: {info.filename!r}")
    if info.file_size > MAX_ZIP_MEMBER_BYTES:
        raise ValueError(f"zip member too large: {info.filename} ({info.file_size} bytes)")
    return zf.read(info)


def _pick_best_inline_html_member(
    zf: zipfile.ZipFile, *, max_bytes: int = FIXTURE_MAX_BYTES
) -> tuple[str, bytes] | None:
    """Picks the SINGLE inline-XBRL HTML member under max_bytes containing the most
    ix:nonFraction elements -- never truncates an HTML fixture mid-tag; a smaller whole
    member is chosen instead."""
    best: tuple[str, bytes, int] | None = None
    for info in zf.infolist():
        name = info.filename
        if _is_unsafe_member_name(name) or not name.lower().endswith(".html"):
            continue
        if info.file_size > MAX_ZIP_MEMBER_BYTES or info.file_size > max_bytes:
            continue
        data = zf.read(info)
        count = data.count(b"ix:nonFraction")
        if best is None or count > best[2]:
            best = (name, data, count)
    if best is None:
        return None
    return best[0], best[1]


# ---------------------------------------------------------------------------
# IDX binary download -- CurlCffiFetcher's Fetcher-protocol surface (fetch_json/
# fetch_text) is Phase 2 frozen and deliberately not extended with a bytes method here.
# This reaches into the fetcher's already-warmed session directly (same session used for
# the JSON call that preceded it on the same instance -- no extra warm-up round trip).
# ---------------------------------------------------------------------------


def _download_idx_binary(
    fetcher: Fetcher, path: str, *, referer_page: str, max_bytes: int
) -> bytes | None:
    session = getattr(fetcher, "_session", None)
    url_fn = getattr(fetcher, "_url", None)
    if session is None or url_fn is None:
        return None
    # GetAnnouncement's FullSavePath is already an absolute https:// URL; GetFinancialReport's
    # Attachment.File_Path is a relative /Portals/0/StaticData/... path (strip /Portals/0,
    # exactly like idx_fetch.CurlCffiFetcher._url does for its own JSON calls).
    url = path if path.startswith("http://") or path.startswith("https://") else url_fn(path)
    referer = url_fn(referer_page) if referer_page else url
    try:
        resp = session.get(url, headers={"Referer": referer}, timeout=REQUEST_TIMEOUT)
    except Exception as exc:
        print(f"    binary download failed: {type(exc).__name__}: {exc}")
        return None
    if resp.status_code >= 400:
        print(f"    binary download http_error: {resp.status_code}")
        return None
    content_length = resp.headers.get("content-length") or resp.headers.get("Content-Length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                print("    binary download refused: oversized_response (Content-Length)")
                return None
        except ValueError:
            pass
    payload = getattr(resp, "content", None)
    if payload is None:
        payload = resp.text.encode("utf-8")
    if len(payload) > max_bytes:
        print("    binary download refused: oversized_response (actual payload)")
        return None
    return bytes(payload)


def _fetch_text_with_retry(
    fetcher: Fetcher, path: str, *, referer_page: str, retrying: Retrying
) -> TextFetchResult:
    result: TextFetchResult = retrying(fetcher.fetch_text, path, referer_page=referer_page)
    return result


def _fetch_bytes_with_retry(
    fetcher: HttpxFetcher,
    path: str,
    *,
    referer_page: str,
    max_bytes: int,
    sleep: Callable[[float], None],
    attempts: int = 3,
) -> BytesOk | StaleData:
    result: BytesOk | StaleData = StaleData(feed=path, reason="not_attempted", retriable=True)
    for attempt in range(attempts):
        result = fetcher.fetch_bytes(path, referer_page=referer_page, max_bytes=max_bytes)
        if isinstance(result, BytesOk) or not result.retriable:
            return result
        if attempt < attempts - 1:
            pace_httpx(sleep=sleep)
    return result


def _stale_result(result: StaleData) -> dict[str, object]:
    return {"outcome": "stale", "reason": result.reason, "retriable": result.retriable}


# ---------------------------------------------------------------------------
# Execution context + step implementations
# ---------------------------------------------------------------------------


@dataclass
class Context:
    settings: Settings
    fixtures_dir: Path
    raw_dir: Path
    idx_curl_fetcher: Fetcher
    idx_index_fetcher: HttpxFetcher
    bi_fetcher: HttpxFetcher
    ksei_fetcher: HttpxFetcher
    sleep: Callable[[float], None]


IHSG_CHART_PATH = "/primary/helper/GetIndexChart?indexCode=COMPOSITE&period=1Y"
IHSG_CHART_KEEP_POINTS = 60
IHSG_MONTH_YEAR = 2021
IHSG_MONTH_MONTH = 9
BI_USDIDR_START = "1/1/2026"
BI_USDIDR_END = "2/28/2026"
BI_RATE_PATH = "/id/statistik/indikator/bi-rate.aspx"
KSEI_DATE = "20260630"
IDX_FINANCIAL_REPORT_REFERER = "/en/listed-companies/company-profiles"
IDX_ANNOUNCEMENTS_REFERER = "/en/news/announcements"
CA_RATIO_KEYWORDS = ("HMETD", "Memesan Efek Terlebih Dahulu", "PMHMETD", "Rights Issue")
# "Penambahan Modal TANPA Hak Memesan Efek Terlebih Dahulu" (PMTHMETD) is the OPPOSITE
# event -- a capital raise WITHOUT pre-emptive rights. Live-verified 2026-08-14: a raw
# "Memesan Efek Terlebih Dahulu" keyword match without this exclusion picked up exactly
# one of these (BNGA, 2023-10-12) on the first capture attempt.
CA_RATIO_EXCLUDE_SUBSTRINGS = ("tanpa hmetd", "tanpa hak memesan", "pmthmetd")
CA_RATIO_PAGE_SIZE = 200
CA_RATIO_MAX_PAGES = 5
CA_RATIO_DATE_FROM = "20230701"  # 03-RESEARCH.md: GetAnnouncement's practical retention floor


def _trim_chart_points(payload: object, *, keep: int) -> dict[str, object]:
    if isinstance(payload, dict) and isinstance(payload.get("ChartData"), list):
        points = payload["ChartData"]
        trimmed = dict(payload)
        trimmed["ChartData"] = points[:keep]
        trimmed["_fixture_note"] = (
            f"trimmed to {keep} of {len(points)} points (GOV-02); captured live"
        )
        return trimmed
    return {"_fixture_note": "unexpected payload shape", "raw": payload}


def step_ihsg_chart(ctx: Context) -> dict[str, object]:
    retrying = default_httpx_retrying("ihsg_chart", sleep=ctx.sleep)
    result = fetch_with_retry(
        ctx.idx_index_fetcher,
        IHSG_CHART_PATH,
        referer_page="/",
        feed="ihsg_chart",
        retrying=retrying,
    )
    if not isinstance(result, Ok):
        return _stale_result(result)
    trimmed = _trim_chart_points(result.data, keep=IHSG_CHART_KEEP_POINTS)
    size = _write_json_fixture(ctx.fixtures_dir / "idx_index_chart_composite.json", trimmed)
    return {"outcome": "ok", "bytes": size}


def _ihsg_month_path(year: int, month: int) -> str:
    query = base64.b64encode(
        json.dumps({"year": year, "month": month, "quarter": 0, "type": "monthly"}).encode()
    ).decode()
    return (
        "/primary/DigitalStatistic/GetApiData"
        f"?urlName=LINK_DAILY_IDX_INDICES&query={query}&isPrint=False&cumulative=false"
    )


def step_ihsg_month(ctx: Context) -> dict[str, object]:
    path = _ihsg_month_path(IHSG_MONTH_YEAR, IHSG_MONTH_MONTH)
    retrying = default_httpx_retrying("ihsg_month", sleep=ctx.sleep)
    result = fetch_with_retry(
        ctx.idx_index_fetcher, path, referer_page="/", feed="ihsg_month", retrying=retrying
    )
    if not isinstance(result, Ok):
        return _stale_result(result)
    size = _write_json_fixture(
        ctx.fixtures_dir / "idx_digitalstatistic_ihsg_202109.json", result.data
    )
    return {"outcome": "ok", "bytes": size}


def step_bi_usdidr(ctx: Context) -> dict[str, object]:
    query = urlencode({"mts": "USD", "startdate": BI_USDIDR_START, "enddate": BI_USDIDR_END})
    path = f"/biwebservice/wskursbi.asmx/getSubKursLokal3?{query}"
    retrying = default_httpx_retrying("bi_usdidr", sleep=ctx.sleep)
    result = _fetch_text_with_retry(ctx.bi_fetcher, path, referer_page="", retrying=retrying)
    if not isinstance(result, TextOk):
        return _stale_result(result)
    truncated, size = _write_capped(
        ctx.fixtures_dir / "bi_usdidr_sample.xml",
        result.text,
        comment_open="<!--",
        comment_close=" -->",
    )
    return {"outcome": "ok", "truncated": truncated, "bytes": size}


def step_bi_rate(ctx: Context) -> dict[str, object]:
    retrying = default_httpx_retrying("bi_rate", sleep=ctx.sleep)
    result = _fetch_text_with_retry(
        ctx.bi_fetcher, BI_RATE_PATH, referer_page="", retrying=retrying
    )
    if not isinstance(result, TextOk):
        return _stale_result(result)
    truncated, size = _write_bi_rate_html(ctx.fixtures_dir / "bi_rate_page.html", result.text)
    return {"outcome": "ok", "truncated": truncated, "bytes": size}


def step_ksei(ctx: Context) -> dict[str, object]:
    path = f"/Download/BalanceposEfek{KSEI_DATE}.zip"
    result = _fetch_bytes_with_retry(
        ctx.ksei_fetcher, path, referer_page="", max_bytes=KSEI_MAX_ZIP_BYTES, sleep=ctx.sleep
    )
    if not isinstance(result, BytesOk):
        return _stale_result(result)

    ctx.raw_dir.mkdir(parents=True, exist_ok=True)
    (ctx.raw_dir / f"BalanceposEfek{KSEI_DATE}.zip").write_bytes(result.payload)

    zf = zipfile.ZipFile(io.BytesIO(result.payload))
    member = _find_safe_member(zf, suffix=".txt")
    if member is None:
        return {"outcome": "error", "reason": "no_safe_txt_member_in_ksei_zip"}
    data = _safe_read_member(zf, member)
    lines = data.decode("utf-8", errors="replace").splitlines()
    if not lines:
        return {"outcome": "error", "reason": "empty_ksei_txt"}
    header = lines[0]
    code_index = header.split("|").index("Code")
    kept = [header] + [
        row
        for row in lines[1:]
        if len(row.split("|")) > code_index and row.split("|")[code_index] in TRACKED_TICKERS
    ]
    content = "\n".join(kept) + "\n"
    truncated, size = _write_capped(
        ctx.fixtures_dir / "ksei_balancepos_sample.txt", content, comment_open="#"
    )
    return {"outcome": "ok", "truncated": truncated, "bytes": size, "rows_kept": len(kept) - 1}


def _financial_report_path(*, kode_emiten: str, periode: str, year: int = 2025) -> str:
    return (
        "/primary/ListedCompany/GetFinancialReport"
        f"?year={year}&reportType=rdf&periode={periode}&kodeEmiten={kode_emiten}"
        "&EmitenType=s&indexFrom=1&pageSize=100"
    )


def _find_attachment(data: object, *, suffix: str) -> dict[str, object] | None:
    if not isinstance(data, dict):
        return None
    results = data.get("Results")
    if not isinstance(results, list):
        return None
    for filing in results:
        attachments = filing.get("Attachments") if isinstance(filing, dict) else None
        if not isinstance(attachments, list):
            continue
        for att in attachments:
            name = att.get("File_Name", "") if isinstance(att, dict) else ""
            if isinstance(name, str) and name.lower().endswith(suffix):
                return att  # type: ignore[no-any-return]
    return None


def step_xbrl_bbca(ctx: Context) -> dict[str, object]:
    path = _financial_report_path(kode_emiten="BBCA", periode="audit")
    result = fetch_with_retry(
        ctx.idx_curl_fetcher, path, referer_page=IDX_FINANCIAL_REPORT_REFERER, feed="xbrl_bbca"
    )
    if not isinstance(result, Ok):
        return _stale_result(result)
    attachment = _find_attachment(result.data, suffix="inlinexbrl.zip")
    if attachment is None:
        return {"outcome": "not_found", "reason": "no inlineXBRL.zip attachment"}
    file_path = attachment.get("File_Path")
    if not isinstance(file_path, str):
        return {"outcome": "error", "reason": "attachment missing File_Path"}

    pace(sleep=ctx.sleep)
    payload = _download_idx_binary(
        ctx.idx_curl_fetcher,
        file_path,
        referer_page=IDX_FINANCIAL_REPORT_REFERER,
        max_bytes=XBRL_ZIP_MAX_BYTES,
    )
    if payload is None:
        return {"outcome": "stale", "reason": "binary_download_failed"}
    ctx.raw_dir.mkdir(parents=True, exist_ok=True)
    (ctx.raw_dir / "bbca_inlineXBRL.zip").write_bytes(payload)

    zf = zipfile.ZipFile(io.BytesIO(payload))
    picked = _pick_best_inline_html_member(zf)
    if picked is None:
        return {"outcome": "not_found", "reason": "no html member under cap in inlineXBRL.zip"}
    member_name, data = picked
    content = data.decode("utf-8", errors="replace")
    truncated, size = _write_capped(
        ctx.fixtures_dir / "bbca_inline_xbrl_statement.html",
        content,
        comment_open="<!--",
        comment_close=" -->",
    )
    return {"outcome": "ok", "member": member_name, "truncated": truncated, "bytes": size}


def step_xbrl_cbdk(ctx: Context) -> dict[str, object]:
    path = _financial_report_path(kode_emiten="CBDK", periode="tw3")
    result = fetch_with_retry(
        ctx.idx_curl_fetcher, path, referer_page=IDX_FINANCIAL_REPORT_REFERER, feed="xbrl_cbdk"
    )
    if not isinstance(result, Ok):
        return _stale_result(result)
    attachment = _find_attachment(result.data, suffix="instance.zip")
    if attachment is None:
        return {"outcome": "not_found", "reason": "no instance.zip attachment"}
    file_path = attachment.get("File_Path")
    if not isinstance(file_path, str):
        return {"outcome": "error", "reason": "attachment missing File_Path"}

    pace(sleep=ctx.sleep)
    payload = _download_idx_binary(
        ctx.idx_curl_fetcher,
        file_path,
        referer_page=IDX_FINANCIAL_REPORT_REFERER,
        max_bytes=XBRL_ZIP_MAX_BYTES,
    )
    if payload is None:
        return {"outcome": "stale", "reason": "binary_download_failed"}
    ctx.raw_dir.mkdir(parents=True, exist_ok=True)
    (ctx.raw_dir / "cbdk_instance.zip").write_bytes(payload)

    zf = zipfile.ZipFile(io.BytesIO(payload))
    member = _find_safe_member(zf, suffix="instance.xbrl")
    if member is None:
        return {"outcome": "not_found", "reason": "no instance.xbrl member in instance.zip"}
    raw_xml = _safe_read_member(zf, member)
    trimmed, truncated = _truncate_xbrl_instance(raw_xml)
    (ctx.fixtures_dir / "cbdk_instance.xbrl").write_bytes(trimmed)
    return {"outcome": "ok", "member": member, "truncated": truncated, "bytes": len(trimmed)}


def _looks_like_rights_issue(title: str) -> bool:
    low = title.lower()
    if any(x in low for x in CA_RATIO_EXCLUDE_SUBSTRINGS):
        return False
    return any(k.lower() in low for k in CA_RATIO_KEYWORDS)


def _announcement_search_path(
    *, index_from: int, page_size: int, date_from: str, date_to: str
) -> str:
    return (
        "/primary/ListedCompany/GetAnnouncement"
        f"?indexFrom={index_from}&pageSize={page_size}&dateFrom={date_from}&dateTo={date_to}"
        "&lang=id&emitenType=s"
    )


def _first_pdf_url(attachments: object) -> str | None:
    if not isinstance(attachments, list):
        return None
    for att in attachments:
        if not isinstance(att, dict):
            continue
        url = att.get("FullSavePath")
        if isinstance(url, str) and url.lower().endswith(".pdf"):
            return url
    return None


def step_ca_ratio(ctx: Context) -> dict[str, object]:
    """D-07/D-08: automated ratio parsing is Wave 4's job (plan 03-12) -- this step's job
    is only to capture ONE real rights-issue-shaped announcement's extracted text as a
    fixture. If none is found within CA_RATIO_MAX_PAGES, log "not_found" and write
    nothing -- 03-12 falls back to the synthetic ambiguity fixtures per 03-VALIDATION.md."""
    today = dt.datetime.now(dt.UTC).strftime("%Y%m%d")
    for page in range(1, CA_RATIO_MAX_PAGES + 1):
        index_from = (page - 1) * CA_RATIO_PAGE_SIZE + 1
        path = _announcement_search_path(
            index_from=index_from,
            page_size=CA_RATIO_PAGE_SIZE,
            date_from=CA_RATIO_DATE_FROM,
            date_to=today,
        )
        result = fetch_with_retry(
            ctx.idx_curl_fetcher,
            path,
            referer_page=IDX_ANNOUNCEMENTS_REFERER,
            feed=f"ca_ratio_page{page}",
        )
        if not isinstance(result, Ok):
            return _stale_result(result)
        replies = result.data.get("Replies") if isinstance(result.data, dict) else None
        if not isinstance(replies, list) or not replies:
            break

        for item in replies:
            p = item.get("pengumuman") if isinstance(item, dict) else None
            if not isinstance(p, dict):
                continue
            title = f"{p.get('JudulPengumuman', '')} {p.get('PerihalPengumuman', '')}"
            if not _looks_like_rights_issue(title):
                continue
            pdf_url = _first_pdf_url(item.get("attachments"))
            if pdf_url is None:
                continue

            pace(sleep=ctx.sleep)
            payload = _download_idx_binary(
                ctx.idx_curl_fetcher,
                pdf_url,
                referer_page=IDX_ANNOUNCEMENTS_REFERER,
                max_bytes=CA_RATIO_PDF_MAX_BYTES,
            )
            if payload is None:
                continue
            ctx.raw_dir.mkdir(parents=True, exist_ok=True)
            (ctx.raw_dir / "ca_ratio_announcement.pdf").write_bytes(payload)

            import pymupdf

            doc = pymupdf.open(stream=payload, filetype="pdf")
            try:
                text = "\n".join(pg.get_text() for pg in doc)
            finally:
                doc.close()

            truncated, size = _write_capped(
                ctx.fixtures_dir / "ca_ratio_announcement_sample.txt", text, comment_open="#"
            )
            return {
                "outcome": "ok",
                "ticker": str(p.get("Kode_Emiten", "")).strip(),
                "date": p.get("TglPengumuman"),
                "title": title.strip(),
                "truncated": truncated,
                "bytes": size,
            }

        if page < CA_RATIO_MAX_PAGES:
            pace(sleep=ctx.sleep)

    return {
        "outcome": "not_found",
        "reason": "no rights-issue-shaped announcement found in scanned pages",
    }


STEPS: dict[str, Callable[[Context], dict[str, object]]] = {
    "ihsg_chart": step_ihsg_chart,
    "ihsg_month": step_ihsg_month,
    "bi_usdidr": step_bi_usdidr,
    "bi_rate": step_bi_rate,
    "ksei": step_ksei,
    "xbrl_bbca": step_xbrl_bbca,
    "xbrl_cbdk": step_xbrl_cbdk,
    "ca_ratio": step_ca_ratio,
}


# ---------------------------------------------------------------------------
# Logging / resumability -- mirrors scripts/spike_idx_access.py's already_ok() shape
# ---------------------------------------------------------------------------


def log_row(log_path: Path, step: str, outcome_data: dict[str, object]) -> None:
    row: dict[str, object] = {
        "ts": dt.datetime.now(dt.UTC).isoformat(),
        "step": step,
        **outcome_data,
    }
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row) + "\n")


def already_ok(log_path: Path) -> set[str]:
    if not log_path.exists():
        return set()
    ok: set[str] = set()
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("outcome") == "ok" and "step" in row:
                ok.add(row["step"])
    return ok


# ---------------------------------------------------------------------------
# Module-level seams the test suite monkeypatches -- no network access and no real
# wall-clock sleep offline, mirroring scripts/spike_idx_access.py's FETCHER_FACTORY/SLEEP.
# ---------------------------------------------------------------------------


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


def _default_httpx_fetcher_factory(base_url: str) -> HttpxFetcher:
    return HttpxFetcher(base_url=base_url)


FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
HTTPX_FETCHER_FACTORY: Callable[[str], HttpxFetcher] = _default_httpx_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="capture_phase3_fixtures.py",
        description=(
            "Wave 0 fixture capture for Phase 3 (DATA-04/08/12/15). Fetches real IDX/BI/KSEI "
            "payloads and writes GOV-02-safe fixtures into engine/tests/fixtures/. "
            "Resumable via --resume; run a single step with --only."
        ),
    )
    parser.add_argument(
        "--only", type=str, default=None, choices=sorted(STEP_ORDER), help="run exactly one step"
    )
    parser.add_argument(
        "--resume", action="store_true", help="skip steps already logged with outcome 'ok'"
    )
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSONL evidence log path")
    parser.add_argument(
        "--fixtures-dir", type=Path, default=FIXTURES_DIR, help="fixture output directory"
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=None,
        help="override settings.raw_data_dir for downloaded archives/PDFs",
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

    fixtures_dir: Path = args.fixtures_dir
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    raw_dir: Path = args.raw_dir if args.raw_dir is not None else settings.raw_data_dir
    raw_dir.mkdir(parents=True, exist_ok=True)

    skip = already_ok(args.log) if args.resume else set()
    steps_to_run = [args.only] if args.only else [s for s in STEP_ORDER if s not in skip]

    print(f"capture_phase3_fixtures -- steps to run: {steps_to_run}")

    ctx = Context(
        settings=settings,
        fixtures_dir=fixtures_dir,
        raw_dir=raw_dir,
        idx_curl_fetcher=FETCHER_FACTORY(settings),
        idx_index_fetcher=HTTPX_FETCHER_FACTORY(settings.base_url),
        bi_fetcher=HTTPX_FETCHER_FACTORY(BI_BASE),
        ksei_fetcher=HTTPX_FETCHER_FACTORY(KSEI_BASE),
        sleep=SLEEP,
    )

    exit_code = 0
    for i, step in enumerate(steps_to_run):
        print(f"-- {step} --")
        func = STEPS[step]
        try:
            outcome = func(ctx)
        except Exception as exc:  # a single step must never take the whole run down
            outcome = {"outcome": "error", "reason": f"{type(exc).__name__}: {exc}"}
        log_row(args.log, step, outcome)
        print(f"   {outcome}")
        if outcome.get("outcome") not in ("ok", "not_found"):
            exit_code = 1
        if i < len(steps_to_run) - 1:
            pace_httpx(
                sleep=ctx.sleep
            )  # light inter-step gap; IDX-specific pacing is per-step above

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
