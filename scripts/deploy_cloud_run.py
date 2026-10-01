"""scripts/deploy_cloud_run.py -- Phase 14, CLOUD-01/CLOUD-02/CLOUD-06.

The single entry point for every `gcloud run` mutation against the services declared in
`infra/cloud_run.json` (written in plan 14-05, once the real GCP project number exists). Every
deploy, restart, ingress change and teardown for both `vinn-oauth-spike` (the throwaway
OAuth-pattern validation stub, D-05/D-07) and the real `idx-data` service goes through this
script, so the gcloud flags cannot drift between invocations the way a hand-typed command
repeated four times across the phase would.

CLOUD-06 invariant: `build_env` returns a FIXED set of 7 non-secret keys. Every secret --
the Neon DSN, the GitHub OAuth client secret, the JWT signing key, the storage encryption key,
plus a service's optional `extra_secrets` (Phase 16: idx-journal's `IDX_GITHUB_TOKEN`) --
travels only as a `--set-secrets` reference (`NAME=secret-name:latest`), never as a literal
`--set-env-vars` value. The service configuration a reviewer or an automated routine reads back
via `gcloud run services describe` therefore never contains a plaintext secret -- only a
`secret-name:version` reference. This is the entire CLOUD-06 mechanism; it is enforced here by
construction (no code path in this script ever writes a secret value into an argv element or an
env-vars-file line), not by convention.

CLOUD-02 deviation from Google's own `deploy-remote-mcp-server` tutorial: this script always
passes `--allow-unauthenticated`. Claude's custom connector has no GCP identity to present at
the ingress layer, so Cloud Run's IAM-gated default (the tutorial's `--no-allow-unauthenticated`)
would reject every call before FastMCP's `GitHubProvider` ever runs. `GitHubProvider` is the sole
application-layer gate -- see `mcp_servers/idx_data/auth.py` (added by a sibling plan in this
same wave).

CLOUD-01 flag: `--min-instances=0`. One always-on Cloud Run instance costs roughly $50/month,
which is this project's entire infra budget (CLAUDE.md Constraints). `--max-instances=1` caps
both cost and the number of concurrent connections this service can open against Neon (T-14-18).

Secrets are always pinned to `:latest` in the `--set-secrets` reference. A rotated secret (see
`scripts/provision_cloud_run_db_role.py`) only takes effect on the next revision -- that is what
the `restart` subcommand exists to force, since Cloud Run resolves `:latest` at container start,
not continuously.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path("infra/cloud_run.json")
REPO_ROOT = Path(__file__).resolve().parents[1]

# The complete schema this script (and provision_cloud_run_db_role.py) reads from
# infra/cloud_run.json. Both scripts share this contract -- see the plan's <interfaces> block.
_TOP_LEVEL_KEYS = (
    "project_id",
    "project_number",
    "region",
    "runtime_service_account",
    "postgres_dsn_secret",
    "db_role",
    "services",
)
_SERVICE_KEYS = (
    "module",
    "secret_prefix",
    "github_oauth_client_id",
    "allowed_github_ids",
    "oauth_kv_table",
)

_EXTRA_SECRET_ENV_RE = re.compile(r"^IDX_[A-Z0-9_]+$")
_SECRET_NAME_RE = re.compile(r"^[a-z0-9-]+$")
_BASE_SECRET_ENV = (
    "IDX_POSTGRES_DSN",
    "IDX_GITHUB_OAUTH_CLIENT_SECRET",
    "IDX_MCP_JWT_SIGNING_KEY",
    "IDX_MCP_STORAGE_ENCRYPTION_KEY",
)

_VALID_INGRESS = ("all", "internal")

# CLOUD-07 sequencing: `delete_argv` refuses every service except the disposable spike, so this
# script structurally cannot be used to tear down the real idx-data deployment (T-14-17).
_DELETABLE_SERVICES = ("vinn-oauth-spike",)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load and validate `infra/cloud_run.json`. Raises ValueError naming the specific missing
    key -- top-level or per-service -- rather than a generic KeyError deep in some other
    function."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    for key in _TOP_LEVEL_KEYS:
        if key not in raw:
            raise ValueError(f"infra/cloud_run.json is missing required top-level key: {key!r}")
    services = raw["services"]
    for service_name, service_cfg in services.items():
        for key in _SERVICE_KEYS:
            if key not in service_cfg:
                raise ValueError(
                    f"infra/cloud_run.json service {service_name!r} is missing required key: "
                    f"{key!r}"
                )
    return raw


def _service_config(cfg: dict[str, Any], service: str) -> dict[str, Any]:
    services = cfg["services"]
    if service not in services:
        raise ValueError(f"unknown service {service!r}; known services: {sorted(services)}")
    return services[service]


def base_url(cfg: dict[str, Any], service: str) -> str:
    """Cloud Run's deterministic URL shape: https://{service}-{project_number}.{region}.run.app"""
    return f"https://{service}-{cfg['project_number']}.{cfg['region']}.run.app"


def build_env(
    cfg: dict[str, Any],
    service: str,
    *,
    allowed_github_ids_override: str | None = None,
) -> dict[str, str]:
    """The FIXED, non-secret 7-key env-var set for `service`. Raises ValueError when the
    service's `github_oauth_client_id` is still the empty-string placeholder -- the GitHub OAuth
    App has not been created/recorded yet, and deploying with an empty client id would silently
    produce a broken auth gate rather than failing loudly."""
    service_cfg = _service_config(cfg, service)
    client_id = service_cfg["github_oauth_client_id"]
    if client_id == "":
        raise ValueError(
            f"service {service!r} has no github_oauth_client_id recorded yet in "
            "infra/cloud_run.json -- create the GitHub OAuth App first"
        )
    allowed_ids = (
        allowed_github_ids_override
        if allowed_github_ids_override is not None
        else service_cfg["allowed_github_ids"]
    )
    return {
        "IDX_MCP_TRANSPORT": "http",
        "IDX_MCP_MODULE": service_cfg["module"],
        "IDX_EGRESS_LABEL": f"cloud-run-{cfg['region']}",
        "IDX_MCP_BASE_URL": base_url(cfg, service),
        "IDX_GITHUB_OAUTH_CLIENT_ID": client_id,
        "IDX_MCP_ALLOWED_GITHUB_IDS": allowed_ids,
        "IDX_MCP_OAUTH_KV_TABLE": service_cfg["oauth_kv_table"],
    }


def secrets_flag(cfg: dict[str, Any], service: str) -> str:
    """The single `--set-secrets=...` argv element carrying every secret reference for
    `service`. Never a plaintext value -- always `ENV_NAME=secret-name:latest`."""
    service_cfg = _service_config(cfg, service)
    prefix = service_cfg["secret_prefix"]
    pairs = [
        ("IDX_POSTGRES_DSN", f"{cfg['postgres_dsn_secret']}:latest"),
        ("IDX_GITHUB_OAUTH_CLIENT_SECRET", f"{prefix}-github-oauth-client-secret:latest"),
        ("IDX_MCP_JWT_SIGNING_KEY", f"{prefix}-jwt-signing-key:latest"),
        ("IDX_MCP_STORAGE_ENCRYPTION_KEY", f"{prefix}-storage-encryption-key:latest"),
    ]
    for env_name, secret in sorted(service_cfg.get("extra_secrets", {}).items()):
        if not _EXTRA_SECRET_ENV_RE.match(env_name):
            raise ValueError(
                f"service {service!r} extra_secrets entry {env_name!r} is not a valid env name "
                "(expected ^IDX_[A-Z0-9_]+$)"
            )
        if env_name in _BASE_SECRET_ENV:
            raise ValueError(
                f"service {service!r} extra_secrets entry {env_name!r} collides with a base secret"
            )
        if not isinstance(secret, str) or not _SECRET_NAME_RE.match(secret):
            raise ValueError(
                f"service {service!r} extra_secrets entry {env_name!r} has an invalid secret "
                "name (expected ^[a-z0-9-]+$)"
            )
        pairs.append((env_name, f"{secret}:latest"))
    joined = ",".join(f"{name}={ref}" for name, ref in pairs)
    return f"--set-secrets={joined}"


def deploy_argv(cfg: dict[str, Any], service: str, env_file: Path) -> list[str]:
    """The full `gcloud run deploy` argv for `service`. Contains no `--set-env-vars` /
    `--update-env-vars` element (CLOUD-06) and no `--no-allow-unauthenticated` (CLOUD-02)."""
    return [
        "gcloud",
        "run",
        "deploy",
        service,
        "--source",
        ".",
        f"--project={cfg['project_id']}",
        f"--region={cfg['region']}",
        f"--service-account={cfg['runtime_service_account']}",
        "--allow-unauthenticated",
        "--min-instances=0",
        "--max-instances=1",
        "--cpu=1",
        "--memory=1Gi",
        "--cpu-boost",
        "--timeout=300",
        f"--env-vars-file={env_file}",
        secrets_flag(cfg, service),
        "--quiet",
    ]


def restart_argv(cfg: dict[str, Any], service: str, *, nonce: str) -> list[str]:
    """Force a new revision (so `:latest` secret references are re-resolved) without changing
    any other config, by setting a throwaway env var to a fresh value."""
    return [
        "gcloud",
        "run",
        "services",
        "update",
        service,
        f"--project={cfg['project_id']}",
        f"--region={cfg['region']}",
        f"--update-env-vars=IDX_RESTART_NONCE={nonce}",
        "--quiet",
    ]


def ingress_argv(cfg: dict[str, Any], service: str, ingress: str) -> list[str]:
    if ingress not in _VALID_INGRESS:
        raise ValueError(f"ingress must be one of {_VALID_INGRESS}, got {ingress!r}")
    return [
        "gcloud",
        "run",
        "services",
        "update",
        service,
        f"--project={cfg['project_id']}",
        f"--region={cfg['region']}",
        "--quiet",
        f"--ingress={ingress}",
    ]


def delete_argv(cfg: dict[str, Any], service: str) -> list[str]:
    """Refuses every service other than the disposable spike (T-14-17) -- the real idx-data
    service is torn down, if ever, by hand outside this script's blast radius."""
    if service not in _DELETABLE_SERVICES:
        raise ValueError(
            f"delete_argv refuses to delete {service!r}; only {_DELETABLE_SERVICES} may be "
            "deleted by this script -- the real service is never torn down by automation"
        )
    return [
        "gcloud",
        "run",
        "services",
        "delete",
        service,
        f"--project={cfg['project_id']}",
        f"--region={cfg['region']}",
        "--quiet",
    ]


def write_env_file(env: dict[str, str], directory: Path) -> Path:
    """Write `env` as a YAML file gcloud's `--env-vars-file` flag reads: one `KEY: "value"`
    line per key, JSON-quoted so commas/colons in a value stay safe. Holds only non-secret
    references and plain values (see this module's own docstring), so printing its path/contents
    is safe -- never a plaintext secret."""
    path = directory / "env-vars.yaml"
    lines = [f"{key}: {json.dumps(value)}" for key, value in env.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run_deploy(cfg: dict[str, Any], service: str, allowed_github_ids_override: str | None) -> int:
    env = build_env(cfg, service, allowed_github_ids_override=allowed_github_ids_override)
    with tempfile.TemporaryDirectory() as tmpdir:
        env_file = write_env_file(env, Path(tmpdir))
        argv = deploy_argv(cfg, service, env_file)
        # argv holds only secret REFERENCES (name:version) and non-secret env values -- never a
        # plaintext secret -- so printing it here is safe (see module docstring).
        print(" ".join(argv))
        subprocess.run(argv, check=True, cwd=REPO_ROOT)
    return 0


def _run_restart(cfg: dict[str, Any], service: str) -> int:
    nonce = str(int(time.time()))
    argv = restart_argv(cfg, service, nonce=nonce)
    print(" ".join(argv))
    subprocess.run(argv, check=True, cwd=REPO_ROOT)
    return 0


def _run_ingress(cfg: dict[str, Any], service: str, ingress: str) -> int:
    argv = ingress_argv(cfg, service, ingress)
    print(" ".join(argv))
    subprocess.run(argv, check=True, cwd=REPO_ROOT)
    return 0


def _run_url(cfg: dict[str, Any], service: str) -> int:
    computed = base_url(cfg, service)
    print(f"computed: {computed}")
    describe_argv = [
        "gcloud",
        "run",
        "services",
        "describe",
        service,
        f"--project={cfg['project_id']}",
        f"--region={cfg['region']}",
        "--format=value(status.url)",
    ]
    result = subprocess.run(
        describe_argv, check=True, capture_output=True, text=True, cwd=REPO_ROOT
    )
    actual = result.stdout.strip()
    print(f"actual:   {actual}")
    if actual and actual != computed:
        print(
            f"WARNING: computed base_url {computed!r} does not match actual status.url {actual!r}",
            file=sys.stderr,
        )
    return 0


def _run_delete(cfg: dict[str, Any], service: str) -> int:
    argv = delete_argv(cfg, service)
    print(" ".join(argv))
    subprocess.run(argv, check=True, cwd=REPO_ROOT)
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="deploy_cloud_run.py",
        description=(
            "Phase 14 single entry point for gcloud run mutations against the services in "
            "infra/cloud_run.json."
        ),
    )
    parser.add_argument(
        "--config", type=Path, default=DEFAULT_CONFIG_PATH, help="path to infra/cloud_run.json"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    deploy_p = sub.add_parser("deploy")
    deploy_p.add_argument("service")
    deploy_p.add_argument("--allowed-github-ids-override", default=None)

    restart_p = sub.add_parser("restart")
    restart_p.add_argument("service")

    ingress_p = sub.add_parser("ingress")
    ingress_p.add_argument("service")
    ingress_p.add_argument("ingress", choices=_VALID_INGRESS)

    url_p = sub.add_parser("url")
    url_p.add_argument("service")

    delete_p = sub.add_parser("delete")
    delete_p.add_argument("service")

    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    cfg = load_config(args.config)

    if args.command == "deploy":
        return _run_deploy(cfg, args.service, args.allowed_github_ids_override)
    if args.command == "restart":
        return _run_restart(cfg, args.service)
    if args.command == "ingress":
        return _run_ingress(cfg, args.service, args.ingress)
    if args.command == "url":
        return _run_url(cfg, args.service)
    if args.command == "delete":
        return _run_delete(cfg, args.service)
    # pragma: no cover -- argparse's `choices`/subparsers already gate this branch
    raise ValueError(f"unknown command: {args.command!r}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
