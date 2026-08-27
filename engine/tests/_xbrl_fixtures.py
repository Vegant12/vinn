"""engine/tests/_xbrl_fixtures.py -- shared real-filing fixture paths and network-free
fakes for exercising engine/etl/financials.py's `run_for_filing` pipeline in tests.

Extracted out of engine/tests/test_financials_etl.py during 999.1-05 so
engine/tests/test_ratios.py can build a merged `financials.payload` from the SAME real
BBCA/CBDK/BBRI fixtures through the SAME production code path (`run_for_filing`), rather
than reimplementing a second copy of these fakes. test_financials_etl.py imports every name
below rather than defining its own -- there is exactly one copy of this scaffolding in the
repo.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import io
import json
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from psycopg.types.json import Jsonb

from engine.etl.financials import run_for_filing
from engine.ingest.idx_fetch import CurlCffiFetcher

FIXTURES = Path(__file__).resolve().parent / "fixtures"
BBCA_FIXTURE = FIXTURES / "bbca_inline_xbrl_statement.html"
CBDK_FIXTURE = FIXTURES / "cbdk_instance.xbrl"
BBRI_BS_FIXTURE = FIXTURES / "bbri_inline_xbrl_bs.html"
BBRI_IS_FIXTURE = FIXTURES / "bbri_inline_xbrl_is.html"

bbca_only = pytest.mark.skipif(
    not BBCA_FIXTURE.exists(), reason="real captured BBCA fixture not present"
)
cbdk_only = pytest.mark.skipif(
    not CBDK_FIXTURE.exists(), reason="real captured CBDK fixture not present"
)
bbri_only = pytest.mark.skipif(
    not (BBRI_BS_FIXTURE.exists() and BBRI_IS_FIXTURE.exists()),
    reason="real captured BBRI fixture pair not present",
)

AS_OF = dt.date(2026, 8, 15)


@dataclasses.dataclass
class _FakeCurlResponse:
    status_code: int = 200
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    text: str = ""
    content: bytes = b""


class _FakeCurlSession:
    def __init__(self, responses: Sequence[_FakeCurlResponse]) -> None:
        self.calls: list[str] = []
        self._responses = list(responses)

    def get(
        self, url: str, *, headers: dict[str, str] | None = None, timeout: int = 0
    ) -> _FakeCurlResponse:
        self.calls.append(url)
        return self._responses.pop(0) if self._responses else _FakeCurlResponse()


class _FakeFetchOne:
    def __init__(self, result: tuple[int] | None) -> None:
        self._result = result

    def fetchone(self) -> tuple[int] | None:
        return self._result


class _FakeCursor:
    def __init__(self) -> None:
        self.sql = ""
        self.params_seq: list[Mapping[str, object]] = []

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Mapping[str, object]]) -> None:
        self.sql = sql
        self.params_seq = list(params_seq)


class _FakeFinancialsConn:
    """Supports both run_log's conn.execute(...) (already_done/start_run/finish_run)
    and db.upsert_many's conn.cursor() -- the two access patterns run_for_filing
    exercises in a single pipeline."""

    def __init__(self, *, already_done: bool = False) -> None:
        self.cursor_obj = _FakeCursor()
        self.execute_calls: list[tuple[str, object]] = []
        self._already_done = already_done

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj

    def execute(self, sql: str, params: object = None) -> _FakeFetchOne:
        self.execute_calls.append((sql, params))
        if "SELECT 1 FROM etl_run_log" in sql:
            return _FakeFetchOne((1,) if self._already_done else None)
        return _FakeFetchOne(None)


def _fake_conn(
    *, already_done: bool = False
) -> tuple[psycopg.Connection[Any], _FakeFinancialsConn]:
    conn = _FakeFinancialsConn(already_done=already_done)
    return cast("psycopg.Connection[Any]", conn), conn


def _index_payload(file_name: str, file_path: str) -> dict[str, object]:
    return {"Results": [{"Attachments": [{"File_Name": file_name, "File_Path": file_path}]}]}


def _build_zip(members: Mapping[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buf.getvalue()


def _json_response(payload: object) -> _FakeCurlResponse:
    return _FakeCurlResponse(
        status_code=200,
        headers={"content-type": "application/json"},
        text=json.dumps(payload),
    )


def _scripted_fetcher(responses: Sequence[_FakeCurlResponse]) -> CurlCffiFetcher:
    session = _FakeCurlSession(responses)
    return CurlCffiFetcher(session_factory=lambda: session)


def _jsonb_obj(value: object) -> Any:
    assert isinstance(value, Jsonb)
    return value.obj


def merged_payload_from_fixture(
    members: Mapping[str, bytes],
    *,
    ticker: str,
    periode: str,
    tmp_path: Path,
    as_of: dt.date = AS_OF,
) -> dict[str, dict[str, object]]:
    """Run a real fixture archive through the production `run_for_filing` pipeline
    (network-free, via a scripted fetcher and a fake connection) and return one PERIOD's
    payload entries merged across every statement upsert row -- item_keys are unique across
    statements (IS/BS/CF/RATIO), so the merge is lossless.

    Used by both test_financials_etl.py's context-selection tests and
    test_ratios.py's golden-file fixture builder, so both exercise the SAME code path
    production uses rather than a hand-written imitation of it."""
    archive = _build_zip(dict(members))
    index = _index_payload("inlineXBRL.zip", "/Portals/0/StaticData/x/inlineXBRL.zip")
    fetcher = _scripted_fetcher(
        [_FakeCurlResponse(), _json_response(index), _FakeCurlResponse(content=archive)]
    )
    conn, fake = _fake_conn()
    run_for_filing(
        conn, fetcher, ticker=ticker, year=2025, periode=periode, as_of=as_of, raw_dir=tmp_path
    )
    merged: dict[str, dict[str, object]] = {}
    for row in fake.cursor_obj.params_seq:
        merged.update(_jsonb_obj(row["payload"]))
    return merged
