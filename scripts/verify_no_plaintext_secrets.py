"""scripts/verify_no_plaintext_secrets.py -- Phase 14 CLOUD-06 proof (T-14-13).

Cloud Run env vars can be set two ways: `--set-env-vars NAME=value` (a plaintext literal,
visible to anyone with project-viewer access via `gcloud run services describe` or the Console)
or `--set-secrets NAME=SECRET:VERSION` (a Secret Manager reference -- `valueFrom.secretKeyRef` in
the Knative Service spec, the literal value never appears in the service config at all). This
script proves the deployed service used the latter for everything sensitive.

It fails on:
  - any env var whose NAME looks sensitive (SENSITIVE_ENV_RE) but is set as a plaintext `value`
  - any env var whose VALUE looks like a Postgres DSN (DSN_VALUE_RE), regardless of its name
  - any of REQUIRED_SECRET_ENV missing entirely, or present as a plaintext `value` instead of
    `valueFrom.secretKeyRef`

It never prints an env var's literal value -- only the variable NAME -- so a failing run's
output is itself safe to paste into a ticket or chat.

Usage:
    uv run python scripts/verify_no_plaintext_secrets.py --service idx-data --region us-west1 \\
        --project vinn-123456
    uv run python scripts/verify_no_plaintext_secrets.py --from-file service.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from typing import Any

SENSITIVE_ENV_RE = re.compile(
    r"(SECRET|PASSWORD|TOKEN|DSN|SIGNING|ENCRYPTION|_KEY$)", re.IGNORECASE
)
DSN_VALUE_RE = re.compile(r"^postgres(ql)?://", re.IGNORECASE)
REQUIRED_SECRET_ENV = (
    "IDX_POSTGRES_DSN",
    "IDX_GITHUB_OAUTH_CLIENT_SECRET",
    "IDX_MCP_JWT_SIGNING_KEY",
    "IDX_MCP_STORAGE_ENCRYPTION_KEY",
)


# Per-service additional required secrets (Phase 16: idx-journal's GraphQL PAT).
REQUIRED_SECRET_ENV_BY_SERVICE: dict[str, tuple[str, ...]] = {
    "idx-journal": ("IDX_GITHUB_TOKEN",),
}


def _containers(service: dict[str, Any]) -> list[dict[str, Any]]:
    return service.get("spec", {}).get("template", {}).get("spec", {}).get("containers", []) or []


def find_violations(
    service: dict[str, Any], *, extra_required: tuple[str, ...] = ()
) -> list[str]:
    """Returns an empty list on PASS. Each string names an env var, never its literal value."""
    required_all = REQUIRED_SECRET_ENV + tuple(extra_required)
    violations: list[str] = []
    seen_as_secret: set[str] = set()
    seen_as_plaintext: set[str] = set()

    for container in _containers(service):
        for env_item in container.get("env", []) or []:
            name = env_item.get("name")
            if not name:
                continue
            has_value_from = "valueFrom" in env_item and env_item.get("valueFrom") is not None
            has_literal_value = "value" in env_item and env_item.get("value") is not None

            if has_value_from:
                seen_as_secret.add(name)
                continue

            if has_literal_value:
                seen_as_plaintext.add(name)
                value = str(env_item["value"])

                if name in required_all:
                    violations.append(
                        f"{name} is a required secret but is set as a plaintext value, not "
                        "valueFrom.secretKeyRef"
                    )
                    continue

                if SENSITIVE_ENV_RE.search(name):
                    violations.append(
                        f"{name} looks sensitive by name but is set as a plaintext value"
                    )
                    continue

                if DSN_VALUE_RE.match(value):
                    violations.append(
                        f"{name} has a DSN-shaped plaintext value regardless of its name"
                    )
                    continue

    for required in required_all:
        if required not in seen_as_secret and required not in seen_as_plaintext:
            violations.append(f"{required} is missing entirely -- expected a secretKeyRef")

    return violations


def _describe_service(service: str, region: str, project: str) -> dict[str, Any]:
    result = subprocess.run(
        [
            "gcloud",
            "run",
            "services",
            "describe",
            service,
            "--region",
            region,
            "--project",
            project,
            "--format=json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service", help="Cloud Run service name")
    parser.add_argument("--region", default="us-west1", help="Cloud Run region")
    parser.add_argument("--project", help="GCP project ID")
    parser.add_argument(
        "--from-file",
        help="Read a pre-fetched `gcloud run services describe --format=json` JSON file "
        "instead of calling gcloud (used by tests)",
    )
    args = parser.parse_args()

    if args.from_file:
        with open(args.from_file, encoding="utf-8") as fh:
            service = json.load(fh)
        service_label = args.from_file
    else:
        if not (args.service and args.project):
            print(
                "FATAL: --service and --project are required unless --from-file is given",
                file=sys.stderr,
            )
            return 1
        service = _describe_service(args.service, args.region, args.project)
        service_label = args.service

    extra_required = REQUIRED_SECRET_ENV_BY_SERVICE.get(args.service or "", ())
    violations = find_violations(service, extra_required=extra_required)

    if violations:
        print(
            f"FATAL: {service_label} has plaintext secret-like env vars or a missing/incorrect "
            "required secret binding:",
            file=sys.stderr,
        )
        for violation in violations:
            print(f"  - {violation}", file=sys.stderr)
        return 1

    print(
        f"OK: {service_label} has no plaintext secret-like env vars and all "
        f"{len(REQUIRED_SECRET_ENV) + len(extra_required)} required secrets are Secret Manager "
        "references"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
