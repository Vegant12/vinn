"""engine/tests/test_idx_journal_writes.py -- JRNL-02, JRNL-03, JRNL-05, JRNL-06, STATE-07.

Covers 08-07-PLAN.md Tasks 2 and 3 as migrated by 16-10: update_position and append_event render
bytes at the caller's CAS head and land ONE JournalBackend.commit carrying an idem token. Runs
against a real scratch git repo with a real `origin` remote (scratch_remote) -- there is no
mocking of git, the lock, or the filesystem. Path construction is proved by monkeypatching
REPO_ROOT on the writes module directly (mirrors test_idx_journal_reads.py's pattern for reads).

FastMCP wraps every exception a tool raises or that argument validation rejects -- ToolError,
a bare RuntimeError subclass like JournalUnavailable, or even a raw pydantic pattern-mismatch --
into `fastmcp.exceptions.ToolError` at the Client boundary (verified empirically while building
this suite). `pytest.raises(ToolError)` is therefore the uniform assertion for every refusal
path below regardless of which exception type the tool body actually raised.
"""
from __future__ import annotations

import re
from collections.abc import Generator
from pathlib import Path

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from filelock import FileLock

from engine.checks import event_log
from engine.config import get_settings
from engine.journal.cas import git, lock_path_for, read_cas_token
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.server import mcp
from mcp_servers.idx_journal.tools import writes as writes_module

FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
REL_PATH = "positions/BBCA.md"
IDEM_HEADLINE = re.compile(r" \[idem:[0-9a-f-]{36}\]$")


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """write_with_cas/journal_lock fall back to get_settings() for the unset timeout/
    max_attempts this module doesn't override. Same stub as test_idx_journal_cas.py -- this
    repo has no committed .env (OPS-08/D-06), so Settings.egress_label (the one REQUIRED
    field) is stubbed here rather than touching a real .env or its file-mode gate."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _numstat(repo: Path, rev_range: str = "") -> tuple[int, int]:
    args = ["diff", "--numstat"]
    if rev_range:
        args += rev_range.split()
    out = git(repo, *args).strip()
    if not out:
        return (0, 0)
    added, removed, _path = out.split("\t")
    return (int(added), int(removed))


def _tokens(repo: Path, rel_path: str = REL_PATH) -> tuple[str, str]:
    return read_cas_token(repo, rel_path)


def _seed(repo: Path) -> None:
    dest = repo / REL_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(FIXTURE.read_bytes())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed BBCA")


@pytest.fixture
def journal_repo(
    scratch_repo: Path, scratch_remote: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Path]:
    _seed(scratch_repo)
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")

    monkeypatch.setattr(writes_module, "REPO_ROOT", scratch_repo)
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo


def call_tool(tool_name: str, **kwargs: object) -> dict[str, object]:
    async def _run() -> dict[str, object]:
        async with Client(mcp) as client:
            result = await client.call_tool(tool_name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def _list_tool_names() -> list[str]:
    tools = anyio.run(mcp.list_tools)
    return sorted(t.name for t in tools)


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def test_all_nine_plan_08_07_tools_are_registered() -> None:
    # Renamed from test_exactly_nine_tools_registered (was an exact-equality check) when plan
    # 08-08 registered a tenth tool (commit_decision) on this same shared FastMCP server --
    # unavoidable, correct consequence of that plan's job, not a regression here. The exact
    # total is asserted by engine/tests/test_commit_decision.py::test_exactly_ten_tools_registered.
    assert {
        "append_event",
        "get_open_predictions",
        "get_position",
        "journal_health",
        "list_positions",
        "list_watchlist",
        "read_analysis_artifacts",
        "read_policy",
        "update_position",
    }.issubset(set(_list_tool_names()))


# ---------------------------------------------------------------------------
# update_position -- happy path, one-line diff, commit subject
# ---------------------------------------------------------------------------


def test_update_position_applies_patch_and_commits(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position",
        ticker="BBCA",
        patch={"stop": 8300.0},
        reason="Tightening stop after strong Q2 print.",
        expected_head=head,
        expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    assert data["sha"]
    assert data["changed_fields"] == ["stop"]

    subject = git(journal_repo, "log", "-1", "--format=%s")
    assert subject.startswith("journal(STATE-02): BBCA update stop -- ")
    assert IDEM_HEADLINE.search(subject)


def test_update_position_single_field_patch_is_a_one_line_diff(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="Tightening stop.", expected_head=head, expected_blob=blob,
    )
    assert _numstat(journal_repo, "HEAD~1 HEAD") == (1, 1), (
        "STATE-05 violated.\n" + git(journal_repo, "diff", "HEAD~1", "HEAD")
    )


def test_update_position_multi_field_patch_lists_fields_sorted(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position", ticker="BBCA",
        patch={"stop": 8300.0, "fair_value": 11500.0},
        reason="Bumping fair value and tightening stop.",
        expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["changed_fields"] == ["fair_value", "stop"]
    subject = git(journal_repo, "log", "-1", "--format=%s")
    assert subject.startswith("journal(STATE-02): BBCA update fair_value,stop -- ")


def test_update_position_commit_body_carries_full_reason_and_trailer(
    journal_repo: Path,
) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="Tightening stop after strong Q2 print.\nMore detail on the next line.",
        expected_head=head, expected_blob=blob,
    )
    subject = git(journal_repo, "log", "-1", "--format=%s")
    assert subject.startswith(
        "journal(STATE-02): BBCA update stop -- Tightening stop after strong Q2 print. [idem:"
    )
    body = git(journal_repo, "log", "-1", "--format=%b")
    assert "More detail on the next line." in body
    assert "Journal-Tool: update_position" in body


def test_update_position_pushes_to_origin(
    journal_repo: Path, scratch_remote: Path
) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="Tightening stop.", expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["pushed"] is True
    remote_head = git(scratch_remote, "rev-parse", "main").strip()
    local_head = git(journal_repo, "rev-parse", "HEAD").strip()
    assert remote_head == local_head
    assert data["new_cas_head"] == local_head


# ---------------------------------------------------------------------------
# update_position -- refusals
# ---------------------------------------------------------------------------


def test_update_position_stale_head_refuses_and_leaves_file_identical(
    journal_repo: Path,
) -> None:
    path = journal_repo / REL_PATH
    before = path.read_bytes()
    _head, blob = _tokens(journal_repo)
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "update_position", ticker="BBCA", patch={"stop": 8300.0},
            reason="Tightening stop.",
            expected_head="a" * 40, expected_blob=blob,
        )
    assert "CASConflict" in str(excinfo.value)
    assert path.read_bytes() == before


def test_update_position_stale_blob_refuses_and_leaves_file_identical(
    journal_repo: Path,
) -> None:
    path = journal_repo / REL_PATH
    before = path.read_bytes()
    head, _blob = _tokens(journal_repo)
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "update_position", ticker="BBCA", patch={"stop": 8300.0},
            reason="Tightening stop.",
            expected_head=head, expected_blob="b" * 40,
        )
    assert "CASConflict" in str(excinfo.value)
    assert path.read_bytes() == before


def test_update_position_invalid_merge_refuses_before_writing(journal_repo: Path) -> None:
    path = journal_repo / REL_PATH
    before = path.read_bytes()
    head, blob = _tokens(journal_repo)
    # Fixture's buy_zone is [8900, 9350]; a stop >= 8900 violates "stop below buy_zone[0]".
    with pytest.raises(ToolError):
        call_tool(
            "update_position", ticker="BBCA", patch={"stop": 9000.0},
            reason="Bad stop above buy zone.",
            expected_head=head, expected_blob=blob,
        )
    assert path.read_bytes() == before


def test_update_position_missing_file_refuses(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "update_position", ticker="BBRI", patch={"stop": 8300.0},
            reason="No such file.", expected_head=head, expected_blob=blob,
        )
    assert "does not exist" in str(excinfo.value)


def test_update_position_unwritable_journal_raises_first(journal_repo: Path) -> None:
    (journal_repo / "positions").rename(journal_repo / "positions_moved")
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "update_position", ticker="BBCA", patch={"stop": 8300.0},
            reason="x", expected_head="a" * 40, expected_blob="b" * 40,
        )
    assert "journal is not writable" in str(excinfo.value)


def test_update_position_lock_unavailable_refuses(journal_repo: Path) -> None:
    external_lock = FileLock(str(lock_path_for(journal_repo)), timeout=0)
    external_lock.acquire()
    try:
        head, blob = _tokens(journal_repo)
        with pytest.raises(ToolError):
            call_tool(
                "update_position", ticker="BBCA", patch={"stop": 8300.0},
                reason="x", expected_head=head, expected_blob=blob,
            )
    finally:
        external_lock.release()


def test_update_position_no_change_patch_makes_no_commit(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position", ticker="BBCA", patch={"last_reviewed": "2026-08-04"},
        reason="No-op refresh.", expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is False
    assert data["sha"] is None
    assert data["note"] is not None and "no_change" in data["note"]
    new_head = git(journal_repo, "rev-parse", "HEAD").strip()
    assert new_head == head


def _install_reject_hook(bare: Path) -> None:
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho rejected-by-test >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def test_update_position_push_rejected_is_rolled_back(
    journal_repo: Path, scratch_remote: Path
) -> None:
    """D-10: push-strict. A rejected push un-lands the commit and restores the file."""
    _install_reject_hook(scratch_remote)
    head, blob = _tokens(journal_repo)
    before = (journal_repo / REL_PATH).read_bytes()
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "update_position", ticker="BBCA", patch={"stop": 8300.0},
            reason="Tightening stop.", expected_head=head, expected_blob=blob,
        )
    assert "rolled back" in str(excinfo.value)
    assert git(journal_repo, "rev-parse", "HEAD").strip() == head
    assert (journal_repo / REL_PATH).read_bytes() == before
    assert git(journal_repo, "status", "--porcelain").strip() == ""


def test_update_position_headline_carries_idem_and_chains(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="Tightening stop.", expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["note"] is None and data["pushed"] is True
    headline = git(journal_repo, "log", "-1", "--format=%s")
    assert re.search(r"^journal\(STATE-02\): BBCA update .* \[idem:[0-9a-f-]{36}\]$", headline)
    assert "Journal-Tool: update_position" in git(journal_repo, "log", "-1", "--format=%b")
    assert git(journal_repo, "log", "-1", "--format=%H").strip() == data["new_cas_head"]
    assert git(journal_repo, "rev-parse", f"HEAD:{REL_PATH}").strip() == data["new_cas_blob"]

    # Chain a second write from the returned tokens, no re-read.
    env2 = call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Chained.", expected_head=data["new_cas_head"], expected_blob=data["new_cas_blob"],
    )
    data2 = env2["data"]
    assert isinstance(data2, dict)
    assert data2["committed"] is True


def test_idem_tokens_differ_per_call(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="One.", expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    first = git(journal_repo, "log", "-1", "--format=%s").strip()
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Two.", expected_head=data["new_cas_head"], expected_blob=data["new_cas_blob"],
    )
    second = git(journal_repo, "log", "-1", "--format=%s").strip()
    m1, m2 = (re.search(r"\[idem:([0-9a-f-]{36})\]", x) for x in (first, second))
    assert m1 and m2 and m1.group(1) != m2.group(1)


def test_unrelated_uncommitted_file_survives_write(journal_repo: Path) -> None:
    stray = journal_repo / "notes.txt"
    stray.write_text("local scratch\n", encoding="utf-8")
    head, blob = _tokens(journal_repo)
    call_tool(
        "update_position", ticker="BBCA", patch={"stop": 8300.0},
        reason="Tightening stop.", expected_head=head, expected_blob=blob,
    )
    assert stray.read_text(encoding="utf-8") == "local scratch\n"
    assert "notes.txt" not in git(journal_repo, "show", "--name-only", "--format=", "HEAD")


@pytest.mark.parametrize("tool", ["update_position", "append_event"])
def test_dirty_target_file_refuses_without_overwrite(journal_repo: Path, tool: str) -> None:
    path = journal_repo / REL_PATH
    path.write_text(path.read_text(encoding="utf-8") + "\nlocal edit\n", encoding="utf-8")
    dirty = path.read_bytes()
    head, blob = _tokens(journal_repo)
    kwargs: dict[str, object] = (
        {"patch": {"stop": 8300.0}, "reason": "x"}
        if tool == "update_position"
        else {"date": "2026-08-25", "event_type": "REVIEW", "note": "x"}
    )
    with pytest.raises(ToolError) as excinfo:
        call_tool(tool, ticker="BBCA", expected_head=head, expected_blob=blob, **kwargs)
    assert "positions/BBCA.md has uncommitted local edits" in str(excinfo.value)
    assert path.read_bytes() == dirty
    assert git(journal_repo, "rev-parse", "HEAD").strip() == head


# ---------------------------------------------------------------------------
# append_event -- happy path, append-only, STATE-07 compliance
# ---------------------------------------------------------------------------


def test_append_event_adds_one_row_and_preserves_order(
    journal_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(journal_repo)  # event_log.show() runs `git show` in the cwd
    base = git(journal_repo, "rev-parse", "HEAD").strip()
    head, blob = _tokens(journal_repo)
    env = call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Reviewed, thesis intact.", expected_head=head, expected_blob=blob,
    )
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    new_head = git(journal_repo, "rev-parse", "HEAD").strip()

    old_text = event_log.show(base, REL_PATH) or ""
    new_text = event_log.show(new_head, REL_PATH) or ""
    old_rows, new_rows = event_log.event_rows(old_text), event_log.event_rows(new_text)
    assert event_log.is_order_preserving_superset(old_rows, new_rows)
    assert len(new_rows) == len(old_rows) + 1


def test_append_event_row_shape_report_dash_and_pipe_escaping(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="DELTA",
        note="Price broke | resistance\nnewline here", expected_head=head, expected_blob=blob,
    )
    text = (journal_repo / REL_PATH).read_text(encoding="utf-8")
    assert r"| 2026-08-25 | DELTA | Price broke \| resistance newline here | — |" in text


def test_append_event_with_report_path(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="EARNINGS",
        note="Q3 beat.", expected_head=head, expected_blob=blob,
        report_path="reports/earnings/BBCA-2026Q3.md",
    )
    text = (journal_repo / REL_PATH).read_text(encoding="utf-8")
    assert "| 2026-08-25 | EARNINGS | Q3 beat. | reports/earnings/BBCA-2026Q3.md |" in text


def test_append_event_missing_section_raises(journal_repo: Path) -> None:
    path = journal_repo / REL_PATH
    text = path.read_text(encoding="utf-8").replace("## Event log", "## Something Else")
    path.write_text(text, encoding="utf-8", newline="\n")
    git(journal_repo, "add", "-A")
    git(journal_repo, "commit", "-qm", "remove event log section")
    head, blob = _tokens(journal_repo)

    with pytest.raises(ToolError):
        call_tool(
            "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
            note="x", expected_head=head, expected_blob=blob,
        )


def test_append_event_stale_cas_refuses_and_leaves_file_identical(
    journal_repo: Path,
) -> None:
    path = journal_repo / REL_PATH
    before = path.read_bytes()
    with pytest.raises(ToolError):
        call_tool(
            "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
            note="x", expected_head="a" * 40, expected_blob="b" * 40,
        )
    assert path.read_bytes() == before


def test_append_event_unwritable_journal_raises_first(journal_repo: Path) -> None:
    (journal_repo / "positions").rename(journal_repo / "positions_moved")
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
            note="x", expected_head="a" * 40, expected_blob="b" * 40,
        )
    assert "journal is not writable" in str(excinfo.value)


def test_append_event_numstat_is_one_added_zero_deleted(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Reviewed, thesis intact.", expected_head=head, expected_blob=blob,
    )
    assert _numstat(journal_repo, "HEAD~1 HEAD") == (1, 0)


def test_append_event_report_path_rejects_traversal(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    with pytest.raises(ToolError):
        call_tool(
            "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
            note="x", expected_head=head, expected_blob=blob,
            report_path="../../etc/passwd",
        )


def test_append_event_commit_subject(journal_repo: Path) -> None:
    head, blob = _tokens(journal_repo)
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Reviewed, thesis intact.", expected_head=head, expected_blob=blob,
    )
    subject = git(journal_repo, "log", "-1", "--format=%s")
    assert subject.startswith(
        "journal(STATE-07): BBCA REVIEW on 2026-08-25 -- Reviewed, thesis intact. [idem:"
    )


def test_append_event_real_ci_check_passes_against_the_commit(
    journal_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(journal_repo)
    base = git(journal_repo, "rev-parse", "HEAD").strip()
    head, blob = _tokens(journal_repo)
    call_tool(
        "append_event", ticker="BBCA", date="2026-08-25", event_type="REVIEW",
        note="Reviewed, thesis intact.", expected_head=head, expected_blob=blob,
    )
    new_head = git(journal_repo, "rev-parse", "HEAD").strip()
    assert event_log.main(base, new_head) == 0
