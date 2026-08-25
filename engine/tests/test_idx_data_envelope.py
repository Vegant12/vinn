"""engine/tests/test_idx_data_envelope.py -- D-11 / DSVC-02.

Covers every bullet in 08-01-PLAN.md Task 2's <behavior> block: Envelope[T] structurally
rejects a figure without provenance and a provenance without a figure, preserves explicit
nulls through the FastMCP wire format, and the Ticker constraint rejects every string that is
not exactly four uppercase ASCII letters.
"""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from mcp_servers.envelope import Envelope, Ticker


class _Probe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: int


def test_envelope_with_data_and_as_of_validates() -> None:
    env = Envelope[_Probe](
        as_of=dt.date(2026, 8, 24), source="postgres:ohlcv", data=_Probe(n=1)
    )
    assert env.as_of == dt.date(2026, 8, 24)
    assert env.data == _Probe(n=1)


def test_envelope_gap_form_validates() -> None:
    env = Envelope[_Probe](as_of=None, source="postgres:ohlcv", data=None)
    assert env.as_of is None
    assert env.data is None


def test_envelope_data_without_as_of_raises() -> None:
    with pytest.raises(ValidationError):
        Envelope[_Probe](as_of=None, source="postgres:ohlcv", data=_Probe(n=1))


def test_envelope_as_of_without_data_raises() -> None:
    with pytest.raises(ValidationError):
        Envelope[_Probe](as_of=dt.date(2026, 8, 24), source="postgres:ohlcv", data=None)


def test_envelope_empty_source_raises() -> None:
    with pytest.raises(ValidationError):
        Envelope[_Probe](as_of=dt.date(2026, 8, 24), source="", data=_Probe(n=1))


def test_envelope_extra_key_raises() -> None:
    with pytest.raises(ValidationError):
        Envelope[_Probe](
            as_of=dt.date(2026, 8, 24),
            source="postgres:ohlcv",
            data=_Probe(n=1),
            extra_key="x",  # type: ignore[call-arg]
        )


def test_envelope_model_dump_contains_data_key_even_when_none() -> None:
    env = Envelope[_Probe](as_of=None, source="postgres:ohlcv", data=None)
    dumped = env.model_dump()
    assert set(dumped) == {"as_of", "source", "data"}
    assert dumped["data"] is None
    assert dumped["as_of"] is None


@pytest.mark.parametrize(
    ("value", "should_pass"),
    [
        ("BBCA", True),
        ("bbca", False),
        ("BBC", False),
        ("BBCAX", False),
        ("../../etc/passwd", False),
        ("", False),
    ],
)
def test_ticker_pattern(value: str, should_pass: bool) -> None:
    adapter: TypeAdapter[str] = TypeAdapter(Ticker)
    if should_pass:
        assert adapter.validate_python(value) == value
    else:
        with pytest.raises(ValidationError):
            adapter.validate_python(value)


def test_envelope_roundtrip_through_fastmcp_preserves_explicit_nulls() -> None:
    """Verified during planning against fastmcp 3.4.7: a generic Pydantic model return type
    produces a correct outputSchema and preserves explicit nulls over the wire."""
    from fastmcp import Client, FastMCP

    server = FastMCP("test")

    @server.tool
    def probe_tool() -> Envelope[_Probe]:
        return Envelope[_Probe](as_of=None, source="test", data=None)

    import anyio

    async def _run() -> dict[str, object]:
        async with Client(server) as client:
            result = await client.call_tool("probe_tool")
            return dict(result.structured_content or {})

    structured_content = anyio.run(_run)
    assert structured_content == {"as_of": None, "source": "test", "data": None}
