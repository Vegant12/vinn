"""engine/tests/test_manual_disclosure_entry.py -- ACCESS-06.

Task 1: schema tests against ManualDisclosureEntry / ManualDisclosureAdapter.
Task 2 (added later): CLI script tests -- prompt, append, dedupe-check, commit.
"""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from engine.schema.disclosure import ManualDisclosureAdapter, ManualDisclosureEntry


def _valid() -> dict[str, object]:
    return {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": "2026-08-10",
        "title": "Public Expose",
        "announcement_type": "Pengumuman",
        "url": "https://www.idx.co.id/some/path",
        "source": "MANUAL",
        "entered_at": "2026-08-10T09:00:00+00:00",
        "entered_reason": "automated disclosure feed blocked",
    }


def test_valid_entry_validates() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    assert isinstance(entry, ManualDisclosureEntry)
    assert entry.ticker == "BBCA"


def test_lowercase_ticker_rejected() -> None:
    bad = _valid()
    bad["ticker"] = "bbca"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_five_letter_ticker_rejected() -> None:
    bad = _valid()
    bad["ticker"] = "BBCAX"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_empty_title_rejected() -> None:
    bad = _valid()
    bad["title"] = ""
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_empty_announcement_type_rejected() -> None:
    bad = _valid()
    bad["announcement_type"] = ""
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_unknown_key_rejected() -> None:
    bad = _valid()
    bad["foo"] = 1
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_future_date_rejected() -> None:
    bad = _valid()
    bad["date"] = "2026-08-11"
    bad["entered_at"] = "2026-08-10T09:00:00+00:00"
    with pytest.raises(ValidationError, match="date cannot be in the future"):
        ManualDisclosureAdapter.validate_python(bad)


def test_non_http_url_rejected() -> None:
    bad = _valid()
    bad["url"] = "ftp://example.com"
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_null_url_validates() -> None:
    ok = _valid()
    ok["url"] = None
    entry = ManualDisclosureAdapter.validate_python(ok)
    assert entry.url is None


def test_https_url_validates() -> None:
    ok = _valid()
    ok["url"] = "https://www.idx.co.id/some/path"
    entry = ManualDisclosureAdapter.validate_python(ok)
    assert entry.url == "https://www.idx.co.id/some/path"


def test_wrong_schema_version_rejected() -> None:
    bad = _valid()
    bad["schema_version"] = 2
    with pytest.raises(ValidationError):
        ManualDisclosureAdapter.validate_python(bad)


def test_frozen_model_rejects_assignment() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    with pytest.raises(ValidationError):
        entry.ticker = "BBRI"


def test_entered_at_is_datetime() -> None:
    entry = ManualDisclosureAdapter.validate_python(_valid())
    assert isinstance(entry.entered_at, dt.datetime)
