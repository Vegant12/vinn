"""engine/tests/test_capture_phase3_fixtures.py -- DATA-04/08/12/15, T-03-09/10/11/12.

Loads scripts/capture_phase3_fixtures.py by file path (scripts/ is intentionally not a
package, mirroring test_manual_disclosure_entry.py's loader boilerplate). No network
access anywhere in this file -- every test either exercises pure helpers directly or
injects Fake*/Scripted* doubles for the Fetcher/session seams.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import io
import sys
import zipfile
from collections.abc import Mapping
from pathlib import Path

import pytest

from engine.ingest.idx_fetch import CurlCffiFetcher
from engine.ingest.result import Ok, StaleData

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "capture_phase3_fixtures.py"
_spec = importlib.util.spec_from_file_location("capture_phase3_fixtures", SCRIPT)
assert _spec and _spec.loader
cpf = importlib.util.module_from_spec(_spec)
# The module defines a @dataclass (Context); dataclasses' KW_ONLY-sentinel resolution on
# 3.13 needs the module registered in sys.modules by its __name__ before exec_module runs.
sys.modules[_spec.name] = cpf
_spec.loader.exec_module(cpf)


# ---------------------------------------------------------------------------
# (1) the size guard truncates rather than writing >900 KB (using a small override so
#     the test doesn't need to build near-1MB content)
# ---------------------------------------------------------------------------


def test_write_capped_truncates_over_budget(tmp_path: Path) -> None:
    content = "".join(f"line {i}\n" for i in range(500))
    path = tmp_path / "fixture.txt"

    truncated, size = cpf._write_capped(path, content, max_bytes=200, comment_open="#")

    assert truncated is True
    written = path.read_bytes()
    assert len(written) <= 200
    assert b"TRUNCATED by capture_phase3_fixtures.py" in written


def test_write_capped_does_not_truncate_under_budget(tmp_path: Path) -> None:
    content = "small content\n"
    path = tmp_path / "fixture.txt"

    truncated, size = cpf._write_capped(path, content, max_bytes=900_000)

    assert truncated is False
    assert path.read_text(encoding="utf-8") == content
    assert size == len(content.encode("utf-8"))


def test_write_capped_never_truncates_mid_line(tmp_path: Path) -> None:
    content = "a" * 50 + "\n" + "b" * 50 + "\n" + "c" * 50 + "\n"
    path = tmp_path / "fixture.txt"

    cpf._write_capped(path, content, max_bytes=80, comment_open="#")

    written = path.read_text(encoding="utf-8")
    body_lines = [ln for ln in written.splitlines() if ln and not ln.startswith("#")]
    for line in body_lines:
        assert line in {"a" * 50, "b" * 50, "c" * 50}


# ---------------------------------------------------------------------------
# (2) the zip extractor refuses a member whose name contains ".." and one whose
#     declared file_size exceeds the cap
# ---------------------------------------------------------------------------


def _make_zip(entries: dict[str, bytes]) -> zipfile.ZipFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    buf.seek(0)
    return zipfile.ZipFile(buf)


def test_find_safe_member_rejects_dotdot_name() -> None:
    zf = _make_zip({"../evil.txt": b"data", "safe.txt": b"ok"})

    found = cpf._find_safe_member(zf, suffix=".txt")

    assert found == "safe.txt"


def test_safe_read_member_raises_on_dotdot_name() -> None:
    zf = _make_zip({"../evil.txt": b"data"})

    try:
        cpf._safe_read_member(zf, "../evil.txt")
    except ValueError as exc:
        assert "unsafe zip member name" in str(exc)
    else:
        raise AssertionError("expected ValueError for a zip-slip member name")


def test_safe_read_member_raises_on_leading_slash_name() -> None:
    zf = _make_zip({"/absolute.txt": b"data"})

    try:
        cpf._safe_read_member(zf, "/absolute.txt")
    except ValueError as exc:
        assert "unsafe zip member name" in str(exc)
    else:
        raise AssertionError("expected ValueError for an absolute zip member name")


def test_find_safe_member_refuses_oversized_declared_file_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zf = _make_zip({"big.txt": b"small actual payload"})
    # The real MAX_ZIP_MEMBER_BYTES is 50 MiB -- monkeypatch it down so the test doesn't
    # need to construct an actual 50 MiB zip member to exercise the guard.
    monkeypatch.setattr(cpf, "MAX_ZIP_MEMBER_BYTES", 5)

    found = cpf._find_safe_member(zf, suffix=".txt")

    assert found is None


def test_safe_read_member_raises_on_oversized_declared_file_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zf = _make_zip({"big.txt": b"small actual payload"})
    monkeypatch.setattr(cpf, "MAX_ZIP_MEMBER_BYTES", 5)

    try:
        cpf._safe_read_member(zf, "big.txt")
    except ValueError as exc:
        assert "too large" in str(exc)
    else:
        raise AssertionError("expected ValueError for an oversized declared file_size")


# ---------------------------------------------------------------------------
# (3) a StaleData fetch result is logged and does not raise
# ---------------------------------------------------------------------------


class _StaleFetcher:
    """Always returns StaleData -- exercises step functions' "never raise past this
    boundary" discipline without any network access."""

    def fetch_json(self, path: str, *, referer_page: str) -> Ok | StaleData:
        return StaleData(feed=path, reason="http_error", retriable=False)

    def fetch_text(self, path: str, *, referer_page: str) -> Ok | StaleData:
        return StaleData(feed=path, reason="http_error", retriable=False)


def _minimal_ctx(tmp_path: Path, *, idx_index_fetcher: object | None = None) -> object:
    stale = _StaleFetcher()
    return cpf.Context(
        settings=cpf.Settings(egress_label="test"),
        fixtures_dir=tmp_path / "fixtures",
        raw_dir=tmp_path / "raw",
        idx_curl_fetcher=stale,
        idx_index_fetcher=idx_index_fetcher or stale,
        bi_fetcher=stale,
        ksei_fetcher=stale,
        sleep=lambda _s: None,
    )


def test_stale_result_is_returned_not_raised(tmp_path: Path) -> None:
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "raw").mkdir()
    ctx = _minimal_ctx(tmp_path)

    outcome = cpf.step_ihsg_chart(ctx)

    assert outcome["outcome"] == "stale"
    assert outcome["reason"] == "http_error"
    assert not (tmp_path / "fixtures" / "idx_index_chart_composite.json").exists()


def test_main_logs_stale_step_without_raising(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cpf, "FETCHER_FACTORY", lambda settings: _StaleFetcher())
    monkeypatch.setattr(cpf, "HTTPX_FETCHER_FACTORY", lambda base_url: _StaleFetcher())
    monkeypatch.setattr(cpf, "SLEEP", lambda _s: None)

    log_path = tmp_path / "log.jsonl"
    fixtures_dir = tmp_path / "fixtures"
    exit_code = cpf.main(
        [
            "capture_phase3_fixtures.py",
            "--only",
            "ihsg_chart",
            "--dry-run",
            "--log",
            str(log_path),
            "--fixtures-dir",
            str(fixtures_dir),
            "--raw-dir",
            str(tmp_path / "raw"),
        ]
    )

    assert exit_code == 1  # stale is not "ok"/"not_found" -- a real failure signal
    logged = log_path.read_text(encoding="utf-8")
    assert '"outcome": "stale"' in logged or '"outcome":"stale"' in logged.replace(" ", "")


# ---------------------------------------------------------------------------
# (4) the KSEI filter keeps the header plus only tracked tickers
# ---------------------------------------------------------------------------


def _ksei_zip_bytes() -> bytes:
    header = "Date|Code|Type|Sec. Num|Price|Total"
    rows = [
        header,
        "30-JUN-2026|BBCA|EQUITY|1|100|1",
        "30-JUN-2026|UNTRACKED|EQUITY|1|100|1",
        "30-JUN-2026|RAJA|EQUITY|1|100|1",
    ]
    content = "\n".join(rows).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Balancepos20260630.txt", content)
    return buf.getvalue()


class _KseiBytesFetcher:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def fetch_bytes(self, path: str, *, referer_page: str, max_bytes: int) -> object:
        return cpf.BytesOk(payload=self._payload)


def test_ksei_step_keeps_header_and_only_tracked_tickers(tmp_path: Path) -> None:
    fixtures_dir = tmp_path / "fixtures"
    raw_dir = tmp_path / "raw"
    fixtures_dir.mkdir()
    raw_dir.mkdir()
    ctx = cpf.Context(
        settings=cpf.Settings(egress_label="test"),
        fixtures_dir=fixtures_dir,
        raw_dir=raw_dir,
        idx_curl_fetcher=_StaleFetcher(),
        idx_index_fetcher=_StaleFetcher(),
        bi_fetcher=_StaleFetcher(),
        ksei_fetcher=_KseiBytesFetcher(_ksei_zip_bytes()),
        sleep=lambda _s: None,
    )

    outcome = cpf.step_ksei(ctx)

    assert outcome["outcome"] == "ok"
    written = (fixtures_dir / "ksei_balancepos_sample.txt").read_text(encoding="utf-8")
    lines = [ln for ln in written.splitlines() if ln]
    assert lines[0].startswith("Date|Code")
    codes = [ln.split("|")[1] for ln in lines[1:]]
    assert codes == ["BBCA", "RAJA"]
    assert "UNTRACKED" not in written


# ---------------------------------------------------------------------------
# (5) /Portals/0 is stripped from an attachment path before fetching
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class _FakeCurlResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""
    content: bytes = b"payload-bytes"


class _FakeCurlSession:
    def __init__(self, responses: list[_FakeCurlResponse]) -> None:
        self.calls: list[str] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> _FakeCurlResponse:
        self.calls.append(url)
        return self._responses.pop(0) if self._responses else _FakeCurlResponse()


def test_download_idx_binary_strips_portals_zero_prefix() -> None:
    fake_session = _FakeCurlSession([_FakeCurlResponse(content=b"zipbytes")])
    fetcher = CurlCffiFetcher(session_factory=lambda: fake_session)

    payload = cpf._download_idx_binary(
        fetcher,
        "/Portals/0/StaticData/thing.zip",
        referer_page="/en/page",
        max_bytes=1024,
    )

    assert payload == b"zipbytes"
    assert fake_session.calls == ["https://www.idx.co.id/StaticData/thing.zip"]


def test_download_idx_binary_passes_through_absolute_url() -> None:
    fake_session = _FakeCurlSession([_FakeCurlResponse(content=b"pdfbytes")])
    fetcher = CurlCffiFetcher(session_factory=lambda: fake_session)

    payload = cpf._download_idx_binary(
        fetcher,
        "https://www.idx.co.id/StaticData/announcement.pdf",
        referer_page="/en/news/announcements",
        max_bytes=1024,
    )

    assert payload == b"pdfbytes"
    assert fake_session.calls == ["https://www.idx.co.id/StaticData/announcement.pdf"]


def test_download_idx_binary_refuses_oversized_content_length() -> None:
    fake_session = _FakeCurlSession(
        [_FakeCurlResponse(headers={"content-length": "999999999"}, content=b"irrelevant")]
    )
    fetcher = CurlCffiFetcher(session_factory=lambda: fake_session)

    payload = cpf._download_idx_binary(
        fetcher, "/Portals/0/StaticData/big.zip", referer_page="/en/page", max_bytes=1024
    )

    assert payload is None


# ---------------------------------------------------------------------------
# Bonus: XBRL instance truncation stays well-formed (whole top-level elements only)
# ---------------------------------------------------------------------------


def test_truncate_xbrl_instance_keeps_well_formed_root() -> None:
    xml = (
        b'<?xml version="1.0"?><xbrl xmlns="http://www.xbrl.org/2003/instance">'
        + b"".join(f'<context id="c{i}"><foo>{i}</foo></context>'.encode() for i in range(200))
        + b"</xbrl>"
    )

    trimmed, truncated = cpf._truncate_xbrl_instance(xml, max_bytes=500)

    assert truncated is True
    assert trimmed.startswith(b'<?xml version="1.0"?><xbrl')
    assert trimmed.rstrip().endswith(b"</xbrl>")
    assert len(trimmed) <= 500 + 200  # small headroom for the marker comment itself


def test_truncate_xbrl_instance_noop_under_budget() -> None:
    xml = b'<?xml version="1.0"?><xbrl xmlns="x"><context id="c0"/></xbrl>'

    trimmed, truncated = cpf._truncate_xbrl_instance(xml, max_bytes=900_000)

    assert truncated is False
    assert trimmed == xml


def test_truncate_xbrl_instance_prioritizes_facts_over_contexts() -> None:
    """03-11 regression: a real CBDK filing lists hundreds of <context> elements BEFORE
    any idx-cor:/idx-dei: fact elements. Document-order truncation used to produce a
    fixture with zero facts (well-formed but useless for extract_facts testing) -- facts
    must now survive truncation even when contexts dominate the front of the document."""
    contexts = b"".join(f'<context id="c{i}"><foo>{i}</foo></context>'.encode() for i in range(200))
    facts = (
        b'<idx-cor:SalesAndRevenue contextRef="c0" unitRef="IDR" decimals="-6">123456789'
        b"</idx-cor:SalesAndRevenue>"
        b'<idx-cor:GrossProfit contextRef="c0" unitRef="IDR" decimals="-6">987654321'
        b"</idx-cor:GrossProfit>"
    )
    xml = (
        b'<?xml version="1.0"?><xbrl xmlns="http://www.xbrl.org/2003/instance" '
        b'xmlns:idx-cor="http://www.idx.co.id/xbrl/taxonomy/2020-01-01/cor">'
        + contexts
        + facts
        + b"</xbrl>"
    )

    trimmed, truncated = cpf._truncate_xbrl_instance(xml, max_bytes=500)

    assert truncated is True
    assert b"idx-cor:SalesAndRevenue" in trimmed
    assert b"idx-cor:GrossProfit" in trimmed
    assert trimmed.rstrip().endswith(b"</xbrl>")


# ---------------------------------------------------------------------------
# Bonus: CA-ratio keyword filter excludes "TANPA HMETD" (a capital raise WITHOUT
# pre-emptive rights -- the opposite event) -- live-verified regression, 2026-08-14.
# ---------------------------------------------------------------------------


def test_looks_like_rights_issue_accepts_real_hmetd_title() -> None:
    title = "Pengumuman Rasio dan Jadwal Pelaksanaan Hak Memesan Efek Terlebih Dahulu (PMHMETD)"
    assert cpf._looks_like_rights_issue(title) is True


def test_looks_like_rights_issue_rejects_tanpa_hmetd_title() -> None:
    title = "Rencana Pelaksanaan Penambahan Modal Tanpa Hak Memesan Efek Terlebih Dahulu (PMTHMETD)"
    assert cpf._looks_like_rights_issue(title) is False


def test_looks_like_rights_issue_rejects_pmthmetd_abbreviation() -> None:
    assert cpf._looks_like_rights_issue("Laporan terkait PMTHMETD") is False
