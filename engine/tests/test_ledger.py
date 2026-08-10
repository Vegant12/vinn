"""engine/tests/test_ledger.py -- LEDGER-01/02 real-git integration tests.

Unlike the other suites, these run against the REAL repository, not a scratch repo -- the
property being asserted is that the committed hashes point at the committed blobs, which a
scratch repo cannot demonstrate. Skipped whole-module until ledger/predictions.jsonl exists,
so earlier waves stay green.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

import pytest

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.prediction import PredictionRow

REPO_ROOT = Path(__file__).resolve().parents[2]
LEDGER_PATH = REPO_ROOT / "ledger" / "predictions.jsonl"

pytestmark = pytest.mark.skipif(
    not LEDGER_PATH.exists(), reason="ledger/predictions.jsonl not built yet"
)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout


def _load_rows() -> list[PredictionRow]:
    return [
        PredictionRow.model_validate(json.loads(line))
        for line in LEDGER_PATH.read_text(encoding="utf-8").splitlines()
    ]


def _load_holdings() -> dict[str, PositionHolding]:
    holdings: dict[str, PositionHolding] = {}
    for path in sorted((REPO_ROOT / "positions").glob("*.md")):
        post = read_thesis_file(path)
        position = PositionAdapter.validate_python(post.metadata)
        if isinstance(position, PositionHolding):
            holdings[position.ticker] = position
    return holdings


def test_one_row_per_holding() -> None:
    """LEDGER-01: exactly one row per status: HOLDING position, all honestly backdated."""
    rows = _load_rows()
    holdings = _load_holdings()

    row_tickers = {row.ticker for row in rows}
    holding_tickers = set(holdings)
    assert row_tickers == holding_tickers, (row_tickers, holding_tickers)
    assert len(rows) == len(holdings), "one row per holding, not more, not fewer"

    for row in rows:
        assert row.backdated is True
        note = row.note
        assert note, "note must be non-empty"
        assert "not a contemporaneous record" in note or "not contemporaneous" in note.lower()


def test_no_row_for_watchlist_entries() -> None:
    """D-27 / RESEARCH L.6 row G: a watchlist entry never gets a ledger row."""
    watchlist_dir = REPO_ROOT / "watchlist"
    assert watchlist_dir.exists(), "watchlist/ must exist -- cannot pass vacuously on a deleted dir"

    watchlist_security_ids: set[str] = set()
    for path in sorted(watchlist_dir.glob("*.md")):
        post = read_thesis_file(path)
        sid = post.metadata.get("security_id")
        if sid is not None:
            watchlist_security_ids.add(str(sid))

    ledger_security_ids = {str(row.security_id) for row in _load_rows()}
    assert watchlist_security_ids.isdisjoint(ledger_security_ids)


def test_thesis_hash_resolves() -> None:
    """LEDGER-02: thesis_hash points at the right *path*, not merely at some existing blob."""
    for row in _load_rows():
        # git cat-file -e exits 0 (no exception) iff the object exists.
        git("cat-file", "-e", row.thesis_hash)

        blob_content = git("cat-file", "-p", row.thesis_hash)
        path_content = git("show", f"{row.thesis_hash_commit}:positions/{row.ticker}.md")
        assert blob_content == path_content


def test_thesis_hash_reproducible() -> None:
    """LEDGER-02: recomputing thesis_hash from thesis_hash_commit reproduces the stored value."""
    for row in _load_rows():
        recomputed = git(
            "rev-parse", f"{row.thesis_hash_commit}:positions/{row.ticker}.md"
        ).strip()
        assert recomputed == row.thesis_hash
        assert recomputed.islower()
        assert len(recomputed) == 40


def test_security_id_matches_position() -> None:
    """STATE-08 link: each row's security_id equals the position file's security_id."""
    holdings = _load_holdings()
    for row in _load_rows():
        position = holdings[row.ticker]
        assert position.security_id == row.security_id


def test_maturity_arithmetic() -> None:
    """LEDGER-02: matures_at == made_at + horizon_days, recomputed independently."""
    for row in _load_rows():
        assert row.matures_at == row.made_at + dt.timedelta(days=row.horizon_days)


def test_rows_sorted_and_unique() -> None:
    rows = _load_rows()
    keys = [(row.made_at, row.ticker) for row in rows]
    assert keys == sorted(keys)
    assert len({row.id for row in rows}) == len(rows)


def test_ref_price_is_positive_and_plausible() -> None:
    for row in _load_rows():
        assert row.ref_price > 0
        assert row.ref_price < 1_000_000


def test_no_row_is_graded_yet() -> None:
    for row in _load_rows():
        assert row.graded_at is None
        assert row.outcome_px is None
        assert row.raw_return is None
        assert row.bench_return is None
        assert row.alpha is None
        assert row.hit is None


def test_thesis_hash_detects_a_changed_file(tmp_path: Path) -> None:
    """Negative case: the hash is content-sensitive, not an arbitrary always-matching string."""
    bbca_row = next(row for row in _load_rows() if row.ticker == "BBCA")

    original = (REPO_ROOT / "positions" / "BBCA.md").read_text(encoding="utf-8")
    tampered_path = tmp_path / "BBCA.md"
    tampered_path.write_text(original + "\n", encoding="utf-8", newline="\n")

    tampered_hash = subprocess.run(
        ["git", "hash-object", str(tampered_path)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    assert tampered_hash != bbca_row.thesis_hash
