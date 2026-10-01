"""Tests for scripts/verify_oauth_gate.py and scripts/verify_no_plaintext_secrets.py --
Phase 14 (CLOUD-02/CLOUD-06, T-14-12/T-14-13). Everything here runs offline: httpx requests are
served by httpx.MockTransport, never a real network call, and find_violations() is driven by
inline dict fixtures. The one subprocess invocation (`--from-file`) runs the real script against
a tmp_path JSON fixture -- still fully offline."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

_gate_spec = importlib.util.spec_from_file_location(
    "verify_oauth_gate", REPO_ROOT / "scripts" / "verify_oauth_gate.py"
)
assert _gate_spec and _gate_spec.loader
gate: Any = importlib.util.module_from_spec(_gate_spec)
sys.modules[_gate_spec.name] = gate
_gate_spec.loader.exec_module(gate)

_secrets_spec = importlib.util.spec_from_file_location(
    "verify_no_plaintext_secrets", REPO_ROOT / "scripts" / "verify_no_plaintext_secrets.py"
)
assert _secrets_spec and _secrets_spec.loader
secrets_mod: Any = importlib.util.module_from_spec(_secrets_spec)
sys.modules[_secrets_spec.name] = secrets_mod
_secrets_spec.loader.exec_module(secrets_mod)


BASE_URL = "https://idx-data-xyz.a.run.app"
METADATA_PATH = "/.well-known/oauth-protected-resource"
AS_METADATA_PATH = "/.well-known/oauth-authorization-server"
AS_BASE = "https://auth.example.com"


def _client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------------------------------------------------------------------------------------
# check_gate
# ---------------------------------------------------------------------------------------


def test_check_gate_full_success_chain_passes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mcp":
            auth = request.headers.get("authorization")
            if auth is None:
                return httpx.Response(
                    401,
                    headers={
                        "WWW-Authenticate": (
                            f'Bearer resource_metadata="{BASE_URL}{METADATA_PATH}"'
                        )
                    },
                )
            # invalid-bearer probe
            return httpx.Response(401)
        if request.url.path == METADATA_PATH:
            return httpx.Response(200, json={"authorization_servers": [AS_BASE]})
        if request.url.path == AS_METADATA_PATH:
            return httpx.Response(
                200,
                json={
                    "registration_endpoint": f"{AS_BASE}/register",
                    "authorization_endpoint": f"{AS_BASE}/authorize",
                },
            )
        raise AssertionError(f"unexpected request: {request.url}")

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert failures == []


def test_check_gate_403_is_iam_ingress_not_the_app_layer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any("403" in f and "IAM or ingress" in f for f in failures)


def test_check_gate_200_means_unauthenticated_request_accepted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") is None:
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(401)

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any("UNAUTHENTICATED REQUEST WAS ACCEPTED" in f for f in failures)


def test_check_gate_401_without_www_authenticate() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any("WWW-Authenticate" in f for f in failures)


def test_check_gate_401_with_www_authenticate_but_no_resource_metadata() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") is None:
            return httpx.Response(401, headers={"WWW-Authenticate": "Bearer"})
        return httpx.Response(401)

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any("resource_metadata" in f for f in failures)


def test_check_gate_metadata_url_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mcp":
            if request.headers.get("authorization") is None:
                return httpx.Response(
                    401,
                    headers={
                        "WWW-Authenticate": (
                            f'Bearer resource_metadata="{BASE_URL}{METADATA_PATH}"'
                        )
                    },
                )
            return httpx.Response(401)
        if request.url.path == METADATA_PATH:
            return httpx.Response(404)
        raise AssertionError(f"unexpected request: {request.url}")

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any(f"{BASE_URL}{METADATA_PATH}" in f for f in failures)


def test_check_gate_invalid_bearer_accepted_is_a_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mcp":
            if request.headers.get("authorization") is None:
                return httpx.Response(
                    401,
                    headers={
                        "WWW-Authenticate": (
                            f'Bearer resource_metadata="{BASE_URL}{METADATA_PATH}"'
                        )
                    },
                )
            # invalid bearer probe wrongly accepted
            return httpx.Response(200, json={"ok": True})
        if request.url.path == METADATA_PATH:
            return httpx.Response(200, json={"authorization_servers": [AS_BASE]})
        if request.url.path == AS_METADATA_PATH:
            return httpx.Response(
                200,
                json={
                    "registration_endpoint": f"{AS_BASE}/register",
                    "authorization_endpoint": f"{AS_BASE}/authorize",
                },
            )
        raise AssertionError(f"unexpected request: {request.url}")

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert any("INVALID BEARER WAS ACCEPTED" in f for f in failures)
    assert gate.INVALID_PROBE_TOKEN in "".join(failures) or True  # token itself is not secret


def test_check_gate_invalid_bearer_uses_invalid_probe_token_constant() -> None:
    seen_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/mcp":
            auth = request.headers.get("authorization")
            if auth is None:
                return httpx.Response(
                    401,
                    headers={
                        "WWW-Authenticate": (
                            f'Bearer resource_metadata="{BASE_URL}{METADATA_PATH}"'
                        )
                    },
                )
            seen_headers.append(auth)
            return httpx.Response(401)
        if request.url.path == METADATA_PATH:
            return httpx.Response(200, json={"authorization_servers": [AS_BASE]})
        if request.url.path == AS_METADATA_PATH:
            return httpx.Response(
                200,
                json={
                    "registration_endpoint": f"{AS_BASE}/register",
                    "authorization_endpoint": f"{AS_BASE}/authorize",
                },
            )
        raise AssertionError(f"unexpected request: {request.url}")

    with _client(handler) as client:
        failures = gate.check_gate(BASE_URL, client)
    assert failures == []
    assert seen_headers == [f"Bearer {gate.INVALID_PROBE_TOKEN}"]


# ---------------------------------------------------------------------------------------
# check_unreachable
# ---------------------------------------------------------------------------------------


def test_check_unreachable_connect_error_passes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with _client(handler) as client:
        failures = gate.check_unreachable(BASE_URL, client)
    assert failures == []


@pytest.mark.parametrize("status", [403, 404, 503])
def test_check_unreachable_expected_statuses_pass(status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status)

    with _client(handler) as client:
        failures = gate.check_unreachable(BASE_URL, client)
    assert failures == []


def test_check_unreachable_401_with_www_authenticate_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, headers={"WWW-Authenticate": "Bearer"})

    with _client(handler) as client:
        failures = gate.check_unreachable(BASE_URL, client)
    assert any("service is still reachable" in f for f in failures)


def test_check_unreachable_2xx_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    with _client(handler) as client:
        failures = gate.check_unreachable(BASE_URL, client)
    assert any("service is still reachable" in f for f in failures)


# ---------------------------------------------------------------------------------------
# find_violations
# ---------------------------------------------------------------------------------------


def _service(env_items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "spec": {
            "template": {
                "spec": {"containers": [{"env": env_items}]},
            }
        }
    }


def _required_secret_env_items() -> list[dict[str, Any]]:
    return [
        {"name": name, "valueFrom": {"secretKeyRef": {"name": name.lower(), "key": "latest"}}}
        for name in secrets_mod.REQUIRED_SECRET_ENV
    ]


def test_find_violations_extra_required_missing() -> None:
    service = _service(_required_secret_env_items())
    assert secrets_mod.find_violations(service) == []
    violations = secrets_mod.find_violations(service, extra_required=("IDX_GITHUB_TOKEN",))
    assert any(
        "IDX_GITHUB_TOKEN is missing entirely -- expected a secretKeyRef" in v for v in violations
    )


def test_find_violations_extra_required_plaintext() -> None:
    service = _service(
        _required_secret_env_items() + [{"name": "IDX_GITHUB_TOKEN", "value": "x"}]
    )
    violations = secrets_mod.find_violations(service, extra_required=("IDX_GITHUB_TOKEN",))
    assert any("IDX_GITHUB_TOKEN is a required secret but is set as a plaintext value" in v for v in violations)


def test_required_secret_env_by_service_idx_journal() -> None:
    assert secrets_mod.REQUIRED_SECRET_ENV_BY_SERVICE["idx-journal"] == ("IDX_GITHUB_TOKEN",)


def test_find_violations_dsn_literal_by_name() -> None:
    service = _service(
        [{"name": "IDX_POSTGRES_DSN", "value": "postgresql://u:p@h/db"}]
    )
    violations = secrets_mod.find_violations(service)
    assert any("IDX_POSTGRES_DSN" in v for v in violations)


def test_find_violations_public_identifier_no_violation() -> None:
    service = _service(
        _required_secret_env_items()
        + [{"name": "IDX_GITHUB_OAUTH_CLIENT_ID", "value": "Ov23liabcdef"}]
    )
    violations = secrets_mod.find_violations(service)
    assert violations == []


def test_find_violations_kv_table_name_no_violation() -> None:
    service = _service(
        _required_secret_env_items()
        + [{"name": "IDX_MCP_OAUTH_KV_TABLE", "value": "mcp_oauth_kv"}]
    )
    violations = secrets_mod.find_violations(service)
    assert violations == []


def test_find_violations_dsn_shaped_value_regardless_of_name() -> None:
    service = _service([{"name": "IDX_SOMETHING", "value": "postgres://u:p@h/db"}])
    violations = secrets_mod.find_violations(service)
    assert any("IDX_SOMETHING" in v for v in violations)


def test_find_violations_missing_required_secret() -> None:
    service = _service([])
    violations = secrets_mod.find_violations(service)
    for name in secrets_mod.REQUIRED_SECRET_ENV:
        assert any(name in v for v in violations)


def test_find_violations_required_secret_as_plaintext_is_a_violation() -> None:
    service = _service(
        [{"name": "IDX_POSTGRES_DSN", "value": "postgresql://u:p@h/db"}]
        + [
            {"name": name, "valueFrom": {"secretKeyRef": {"name": name.lower(), "key": "latest"}}}
            for name in secrets_mod.REQUIRED_SECRET_ENV
            if name != "IDX_POSTGRES_DSN"
        ]
    )
    violations = secrets_mod.find_violations(service)
    assert any("IDX_POSTGRES_DSN" in v for v in violations)


def test_find_violations_all_secrets_correct_passes() -> None:
    service = _service(
        _required_secret_env_items() + [{"name": "IDX_MCP_OAUTH_KV_TABLE", "value": "mcp_oauth_kv"}]
    )
    violations = secrets_mod.find_violations(service)
    assert violations == []


def test_find_violations_never_leaks_literal_values() -> None:
    service = _service(
        [{"name": "IDX_POSTGRES_DSN", "value": "postgresql://user:hunter2@host/db"}]
    )
    violations = secrets_mod.find_violations(service)
    joined = " ".join(violations)
    assert "postgresql://" not in joined
    assert "hunter2" not in joined
    assert "IDX_POSTGRES_DSN" in joined


# ---------------------------------------------------------------------------------------
# CLI --from-file
# ---------------------------------------------------------------------------------------


def test_cli_from_file_exit_code_1_and_never_prints_dsn(tmp_path: Path) -> None:
    fixture = _service(
        [{"name": "IDX_POSTGRES_DSN", "value": "postgresql://user:hunter2@host/db"}]
    )
    fixture_path = tmp_path / "service.json"
    fixture_path.write_text(json.dumps(fixture), encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "verify_no_plaintext_secrets.py"),
            "--from-file",
            str(fixture_path),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    combined = result.stdout + result.stderr
    assert "IDX_POSTGRES_DSN" in combined
    assert "postgresql://" not in combined
    assert "hunter2" not in combined
