"""Tests for Dockerfile, .dockerignore and .gcloudignore -- Phase 14 (CLOUD-01/T-14-09).

Offline, text-only: no docker daemon required for the required assertions. If a docker daemon
happens to be available (`docker info` succeeds), an additional best-effort build is attempted
and its outcome is only printed, never asserted -- Cloud Build does the authoritative build in
plan 14-06, this test exists to catch drift in the static files, not to gate on local Docker
availability.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO_ROOT / "Dockerfile"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"
GCLOUDIGNORE = REPO_ROOT / ".gcloudignore"
PYPROJECT = REPO_ROOT / "pyproject.toml"

REQUIRED_IGNORE_ENTRIES = {
    ".env",
    ".env.*",
    ".git",
    ".planning/",
    "positions/",
    "watchlist/",
    "/ledger/",
    "secrets/",
    "*.key",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _non_comment_non_blank_lines(text: str) -> set[str]:
    lines = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.add(line)
    return lines


class TestDockerfile:
    def test_base_image_is_python_3_13_slim(self) -> None:
        text = _read(DOCKERFILE)
        matches = [m for m in text.splitlines() if m.strip() == "FROM python:3.13-slim"]
        assert len(matches) == 1, "Dockerfile must contain exactly one 'FROM python:3.13-slim'"

    def test_uv_sync_frozen_no_dev(self) -> None:
        text = _read(DOCKERFILE)
        assert "uv sync --frozen --no-dev" in text

    def test_runs_as_non_root_user_app(self) -> None:
        text = _read(DOCKERFILE)
        assert re.search(r"^USER app\s*$", text, re.MULTILINE), "Dockerfile must contain 'USER app'"

    def test_transport_baked_in_as_http(self) -> None:
        text = _read(DOCKERFILE)
        assert "IDX_MCP_TRANSPORT=http" in text

    def test_module_selection_defaults_to_idx_data_server(self) -> None:
        text = _read(DOCKERFILE)
        assert "IDX_MCP_MODULE:-mcp_servers.idx_data.server" in text

    def test_no_expose_or_env_port(self) -> None:
        text = _read(DOCKERFILE)
        assert not re.search(r"^\s*(EXPOSE|ENV PORT)", text, re.MULTILINE), (
            "PORT is injected by Cloud Run at deploy time -- must not be hardcoded"
        )

    def test_python_version_matches_pyproject_requires_python(self) -> None:
        pyproject_text = _read(PYPROJECT)
        match = re.search(r'requires-python\s*=\s*">=(\d+\.\d+)', pyproject_text)
        assert match, "pyproject.toml must declare requires-python"
        major_minor = match.group(1)
        dockerfile_text = _read(DOCKERFILE)
        assert f"FROM python:{major_minor}-slim" in dockerfile_text


class TestIgnoreFiles:
    @pytest.mark.parametrize("path", [DOCKERIGNORE, GCLOUDIGNORE])
    def test_contains_required_entries(self, path: Path) -> None:
        entries = _non_comment_non_blank_lines(_read(path))
        missing = REQUIRED_IGNORE_ENTRIES - entries
        assert not missing, f"{path.name} is missing required entries: {missing}"

    def test_gcloudignore_starts_with_self_reference(self) -> None:
        lines = _read(GCLOUDIGNORE).splitlines()
        non_comment = [line for line in lines if line.strip() and not line.strip().startswith("#")]
        assert non_comment[0].strip() == ".gcloudignore"

    def test_dockerignore_and_gcloudignore_entry_sets_match(self) -> None:
        docker_entries = _non_comment_non_blank_lines(_read(DOCKERIGNORE))
        gcloud_entries = _non_comment_non_blank_lines(_read(GCLOUDIGNORE)) - {".gcloudignore"}
        assert docker_entries == gcloud_entries


class TestOptionalDockerBuild:
    def test_docker_build_if_daemon_available(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Best-effort only. Never fails the suite -- if the docker daemon is unreachable this
        test is skipped; if it is reachable and the build fails, the failure is printed but the
        test still passes, since Cloud Build (plan 14-06) is the authoritative build path."""
        try:
            info = subprocess.run(
                ["docker", "info"], capture_output=True, text=True, timeout=10
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pytest.skip("docker not available in this environment")
        if info.returncode != 0:
            pytest.skip("docker daemon not reachable")

        result = subprocess.run(
            ["docker", "build", "-t", "vinn-idx-data:local", "."],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
        with capsys.disabled():
            print(
                f"\n[optional docker build] exit={result.returncode}\n"
                f"stdout tail: {result.stdout[-2000:]}\n"
                f"stderr tail: {result.stderr[-2000:]}"
            )
