"""engine/tests/test_record_override.py -- OVR-01/02/03.

Schema tests for engine/schema/override.py (Task 1) plus CLI tests for
scripts/record_override.py (Task 2).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import typing
import uuid
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from engine.config import get_settings
from engine.schema.override import (
    OVERRIDE_COLUMNS,
    OverrideEntry,
    OverrideEntryAdapter,
)
from engine.tests.conftest import git as scratch_git
from engine.tests.conftest import second_clone, wire_origin

FIXED_DATE = dt.date(2026, 8, 20)
FIXED_RECORDED = dt.date(2026, 8, 21)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Phase 8 / JRNL-02 retrofit: commit_entry now calls journal_lock(repo_root), which falls
    back to get_settings().journal_lock_timeout_seconds when no explicit timeout is given. This
    repo has no committed .env (OPS-08/D-06), so the one REQUIRED Settings field needs stubbing
    here or every commit-path test fails on a pydantic ValidationError before it ever reaches
    git. Mirrors test_idx_journal_cas.py's identical fixture."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _base(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": 1,
        "id": str(uuid.uuid4()),
        "ts": FIXED_DATE,
        "category": "RISK_BLOCK",
        "subject": "BBRI",
        "check_id": "single_position",
        "trigger_id": None,
        "blocked_field": None,
        "engine_verdict": "BLOCK",
        "operator_decision": "PROCEED",
        "reason": "Sizing agreed with broker, exiting over 3 sessions",
        "recorded_at": FIXED_RECORDED,
        "source": "MANUAL",
    }
    payload.update(overrides)
    return payload


# --- 1. RISK_BLOCK entry validates ---


def test_risk_block_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(_base())
    assert entry.subject == "BBRI"
    assert entry.check_id == "single_position"


# --- 2. MATERIALITY entry validates ---


def test_materiality_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="MATERIALITY",
            subject="CBDK",
            check_id=None,
            trigger_id="T_RSI",
            engine_verdict="always_escalates=False",
        )
    )
    assert entry.trigger_id == "T_RSI"


# --- 3. GAP_REFUSAL entry validates ---


def test_gap_refusal_entry_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="GAP_REFUSAL",
            subject="BBRI",
            check_id=None,
            trigger_id="T_STOP",
            blocked_field="indicators.rsi14",
            engine_verdict="REFUSED",
            operator_decision="FORCE_RATING_CHANGE",
        )
    )
    assert entry.blocked_field == "indicators.rsi14"


# --- 4. blank reason raises ---


def test_blank_reason_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(reason=""))


# --- 5. whitespace-only reason raises ---


def test_whitespace_only_reason_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(reason="   "))


# --- 6. RISK_BLOCK with check_id=None raises naming check_id ---


def test_risk_block_missing_check_id_raises() -> None:
    with pytest.raises(ValidationError, match="check_id"):
        OverrideEntryAdapter.validate_python(_base(check_id=None))


# --- 7. RISK_BLOCK also setting trigger_id raises ---


def test_risk_block_with_trigger_id_raises() -> None:
    with pytest.raises(ValidationError, match="trigger_id"):
        OverrideEntryAdapter.validate_python(_base(trigger_id="T_RSI"))


# --- 8. MATERIALITY with trigger_id=None raises naming trigger_id ---


def test_materiality_missing_trigger_id_raises() -> None:
    with pytest.raises(ValidationError, match="trigger_id"):
        OverrideEntryAdapter.validate_python(
            _base(category="MATERIALITY", subject="CBDK", check_id=None, trigger_id=None)
        )


# --- 9. MATERIALITY also setting check_id raises ---


def test_materiality_with_check_id_raises() -> None:
    with pytest.raises(ValidationError, match="check_id"):
        OverrideEntryAdapter.validate_python(
            _base(
                category="MATERIALITY",
                subject="CBDK",
                check_id="single_position",
                trigger_id="T_RSI",
            )
        )


# --- 10. subject=BOOK with check_id=single_position raises ---


def test_book_subject_with_single_position_check_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(
            _base(subject="BOOK", check_id="single_position")
        )


# --- 11. subject=BOOK with check_id=top5_concentration validates ---


def test_book_subject_with_top5_concentration_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(subject="BOOK", check_id="top5_concentration")
    )
    assert entry.subject == "BOOK"


# --- 11a. sector check with free-text subject validates (WA-01 case 1) ---


def test_sector_check_with_free_text_subject_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(check_id="sector", subject="Financials")
    )
    assert entry.subject == "Financials"


# --- 11b. sector check with multiword subject validates ---


def test_sector_check_with_multiword_subject_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(check_id="sector", subject="Basic Materials")
    )
    assert entry.subject == "Basic Materials"


# --- 11c. sector check with BOOK subject raises ---


def test_sector_check_with_book_subject_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(check_id="sector", subject="BOOK"))


# --- 11d. portfolio-wide trigger MATERIALITY with BOOK subject validates (WA-01 case 2) ---


def test_portfolio_wide_trigger_materiality_with_book_subject_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="MATERIALITY",
            check_id=None,
            trigger_id="T_MACRO",
            subject="BOOK",
            engine_verdict="always_escalates=False",
        )
    )
    assert entry.subject == "BOOK"


# --- 11e. portfolio-wide trigger GAP_REFUSAL with BOOK subject validates ---


def test_portfolio_wide_trigger_gap_refusal_with_book_subject_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="GAP_REFUSAL",
            check_id=None,
            trigger_id="T_COMMODITY",
            subject="BOOK",
            blocked_field="macro.bi_rate",
            engine_verdict="REFUSED",
            operator_decision="FORCE_RATING_CHANGE",
        )
    )
    assert entry.subject == "BOOK"


# --- 11f. portfolio-wide trigger MATERIALITY with ticker subject still validates ---


def test_portfolio_wide_trigger_materiality_with_ticker_subject_still_validates() -> None:
    entry = OverrideEntryAdapter.validate_python(
        _base(
            category="MATERIALITY",
            check_id=None,
            trigger_id="T_MACRO",
            subject="BBCA",
            engine_verdict="always_escalates=False",
        )
    )
    assert entry.subject == "BBCA"


# --- 11g. per-ticker trigger MATERIALITY with BOOK subject still raises ---


def test_per_ticker_trigger_materiality_with_book_subject_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(
            _base(
                category="MATERIALITY",
                check_id=None,
                trigger_id="T_RSI",
                subject="BOOK",
                engine_verdict="always_escalates=False",
            )
        )


# --- 11h. PORTFOLIO_WIDE_TRIGGERS is imported, not re-declared ---


def test_portfolio_wide_triggers_is_imported_not_redeclared() -> None:
    import engine.schema.override as override_module
    import engine.schema.trigger as trigger_module

    source = Path(override_module.__file__).read_text(encoding="utf-8")
    assert 'frozenset({"T_MACRO"' not in source
    assert (
        override_module.PORTFOLIO_WIDE_TRIGGERS is trigger_module.PORTFOLIO_WIDE_TRIGGERS
    )


# --- 12. lowercase subject raises ---


def test_lowercase_subject_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(subject="bbri"))


# --- 13. unknown extra key raises ---


def test_extra_key_raises() -> None:
    with pytest.raises(ValidationError):
        OverrideEntryAdapter.validate_python(_base(unexpected_field="nope"))


# --- 14. OVERRIDE_COLUMNS matches declaration order, schema_version first ---


def test_override_columns_matches_declaration_order() -> None:
    assert tuple(OverrideEntry.model_fields) == OVERRIDE_COLUMNS
    assert OVERRIDE_COLUMNS[0] == "schema_version"


# --- 15. reason field has no Literal/enum constraint ---


def test_reason_field_has_no_literal_constraint() -> None:
    annotation = OverrideEntry.model_fields["reason"].annotation
    assert typing.get_origin(annotation) is not Literal


# ==========================================================================================
# CLI tests -- scripts/record_override.py (Task 2)
# ==========================================================================================

# scripts/ is intentionally not a package (no __init__.py) -- load the module by file
# location, matching engine/tests/test_manual_ca_entry.py's loader.
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "record_override.py"
_spec = importlib.util.spec_from_file_location("record_override", SCRIPT)
assert _spec and _spec.loader
rov = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rov)


def reader(answers: list[str]) -> Callable[[str], str]:
    it = iter(answers)
    return lambda _prompt: next(it)


def _prepare_store(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (scratch_repo / "ledger").mkdir()
    wire_origin(scratch_repo)
    store = scratch_repo / "ledger" / "overrides.jsonl"
    monkeypatch.setattr(rov, "REPO_ROOT", scratch_repo)
    monkeypatch.setattr(rov, "STORE_PATH", store)
    return store


RISK_BLOCK_ANSWERS = [
    "2026-08-20",
    "RISK_BLOCK",
    "BBRI",
    "single_position",
    "BLOCK",
    "PROCEED",
    "Sizing agreed with broker, exiting over 3 sessions",
]

MATERIALITY_ANSWERS = [
    "2026-08-20",
    "MATERIALITY",
    "CBDK",
    "T_RSI",
    "always_escalates=False",
    "DOWNGRADE_TO_NO_ACTION",
    "RSI spike is a known one-off, not materially predictive here",
]

GAP_REFUSAL_ANSWERS = [
    "2026-08-20",
    "GAP_REFUSAL",
    "BBRI",
    "T_STOP",
    "indicators.rsi14",
    "REFUSED",
    "FORCE_RATING_CHANGE",
    "Stale RSI feed, manually verified price action against broker terminal",
]


# --- 1. RISK_BLOCK answer set appends exactly one line that round-trips ---


def test_main_risk_block_appends_one_roundtripping_line(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)

    result = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))

    assert result == 0
    lines = store.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    OverrideEntryAdapter.validate_python(json.loads(lines[0]))


# --- 2. appended file ends with exactly one "\n" and no "\r" ---


def test_appended_file_has_lf_only_and_single_trailing_newline(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)

    rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))

    raw = store.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert not raw.endswith(b"\n\n")


# --- 3. MATERIALITY and GAP_REFUSAL answer sets each append successfully ---


def test_main_materiality_appends_successfully(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)

    result = rov.main(["record_override.py"], read=reader(MATERIALITY_ANSWERS))

    assert result == 0
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1


def test_main_gap_refusal_appends_successfully(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)

    result = rov.main(["record_override.py"], read=reader(GAP_REFUSAL_ANSWERS))

    assert result == 0
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1


# --- 4. blank reason returns 1 and writes nothing ---


def test_main_blank_reason_returns_1_without_writing(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)
    answers = RISK_BLOCK_ANSWERS[:-1] + [""]

    result = rov.main(["record_override.py"], read=reader(answers))

    assert result == 1
    assert not store.exists()


# --- 5. duplicate answer set on second call returns 1, mentions "duplicate" ---


def test_main_refuses_duplicate_and_returns_1(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)

    first = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))
    assert first == 0

    second = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))
    assert second == 1
    out = capsys.readouterr().out
    assert "duplicate" in out
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1


# --- 6. --help returns 0 and prints docstring without prompting ---


def test_main_help_returns_0_without_prompting(capsys: pytest.CaptureFixture[str]) -> None:
    result = rov.main(["record_override.py", "--help"])

    assert result == 0
    captured = capsys.readouterr()
    assert "OVR-01/02/03" in captured.out


# --- 7. successful record commits and leaves a clean working tree ---


def test_main_success_commits_and_leaves_clean_tree(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare_store(scratch_repo, monkeypatch)

    result = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))

    assert result == 0
    subject = scratch_git(scratch_repo, "log", "-1", "--pretty=%s")
    assert subject.strip().startswith("ovr(OVR-01):")
    status = scratch_git(scratch_repo, "status", "--porcelain")
    assert status.strip() == ""


# --- 8. module source never references muted_triggers outside the docstring ---


def test_script_source_never_writes_to_muted_triggers() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert source.count("muted_triggers.yml") == 1


# --- 9. recorded_at uses the Jakarta local calendar date, not UTC ---


def test_recorded_at_uses_jakarta_local_date_not_utc() -> None:
    # 00:30 WIB on 2026-08-21 == 17:30 UTC on 2026-08-20. A UTC-derived recorded_at would land
    # on 2026-08-20 -- one day behind the operator's actual local date, and OverrideEntry's own
    # ts-after-recorded_at check would then spuriously reject a same-local-day override.
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(RISK_BLOCK_ANSWERS), now=now)
    assert entry.recorded_at == dt.date(2026, 8, 21)


def test_main_uses_jakarta_local_time_not_utc() -> None:
    import inspect

    source = inspect.getsource(rov.main)
    assert "JAKARTA_TZ" in source
    assert "dt.UTC" not in source


# --- 10. prompt_entry preserves sector-name case (WA-01 case 1, end-to-end via the CLI) ---


SECTOR_ANSWERS = [
    "2026-08-20",
    "RISK_BLOCK",
    "Financials",
    "sector",
    "BLOCK",
    "PROCEED",
    "Sector-wide block disagreed with, single position sized conservatively",
]


def test_prompt_entry_preserves_sector_name_case() -> None:
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(SECTOR_ANSWERS), now=now)
    assert entry.subject == "Financials"


# --- 11. prompt_entry still uppercases a lowercase ticker ---


def test_prompt_entry_still_uppercases_a_lowercase_ticker() -> None:
    answers = RISK_BLOCK_ANSWERS.copy()
    answers[2] = "bbri"  # subject
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(answers), now=now)
    assert entry.subject == "BBRI"


# --- 12. prompt_entry still uppercases the BOOK sentinel ---


def test_prompt_entry_still_uppercases_the_book_sentinel() -> None:
    answers = [
        "2026-08-20",
        "RISK_BLOCK",
        "book",
        "top5_concentration",
        "BLOCK",
        "PROCEED",
        "Concentration accepted this cycle, rebalancing next week",
    ]
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(answers), now=now)
    assert entry.subject == "BOOK"


# --- 13. portfolio-wide trigger BOOK override round-trips through the CLI ---


def test_prompt_entry_portfolio_wide_trigger_book_override_roundtrips() -> None:
    answers = [
        "2026-08-20",
        "MATERIALITY",
        "book",
        "T_MACRO",
        "always_escalates=False",
        "DOWNGRADE_TO_NO_ACTION",
        "Macro trigger was noise for this book on this date",
    ]
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(answers), now=now)
    assert entry.subject == "BOOK"
    assert entry.trigger_id == "T_MACRO"


# ==========================================================================================
# Phase 15 / JRNL-09 -- commit_entry through LocalCloneBackend
# ==========================================================================================


def _origin_of(scratch_repo: Path) -> Path:
    return scratch_repo.parent / f"{scratch_repo.name}-origin.git"


def test_main_success_reaches_origin(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare_store(scratch_repo, monkeypatch)

    assert rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS)) == 0

    subject = scratch_git(_origin_of(scratch_repo), "log", "-1", "--format=%s", "main")
    assert subject.strip().startswith("ovr(OVR-01): ")


def test_main_push_failure_rolls_back_and_reports(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)
    hook = _origin_of(scratch_repo) / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    head_before = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    result = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))

    assert result == 1
    err = capsys.readouterr().err
    assert "push to origin failed" in err
    assert "recorded in ledger/overrides.jsonl but NOT committed" in err
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == head_before
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1


def test_main_diverged_clone_refuses_without_committing(
    scratch_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    _prepare_store(scratch_repo, monkeypatch)
    other = second_clone(_origin_of(scratch_repo), tmp_path_factory.mktemp("other") / "clone")
    scratch_git(other, "commit", "--allow-empty", "-qm", "remote writer")
    scratch_git(other, "push", "-q", "origin", "main")
    scratch_git(scratch_repo, "commit", "--allow-empty", "-qm", "unpushed local")
    head_before = scratch_git(scratch_repo, "rev-parse", "HEAD").strip()

    result = rov.main(["record_override.py"], read=reader(RISK_BLOCK_ANSWERS))

    assert result == 1
    err = capsys.readouterr().err
    assert "diverged" in err
    assert "but NOT committed" in err
    assert scratch_git(scratch_repo, "rev-parse", "HEAD").strip() == head_before


def test_commit_entry_returns_short_head_sha(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _prepare_store(scratch_repo, monkeypatch)
    now = dt.datetime(2026, 8, 21, 0, 30, tzinfo=rov.JAKARTA_TZ)
    entry = rov.prompt_entry(reader(RISK_BLOCK_ANSWERS), now=now)
    rov.append_entry(entry, store)

    sha = rov.commit_entry(entry, repo_root=scratch_repo, store=store)

    assert sha == scratch_git(scratch_repo, "rev-parse", "--short", "HEAD").strip()
