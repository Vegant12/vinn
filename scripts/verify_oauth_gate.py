"""scripts/verify_oauth_gate.py -- Phase 14 D-06 direction-1 proof (T-14-12, CLOUD-02).

Proves that an unauthenticated POST to a deployed idx-data /mcp endpoint is rejected by the
FastMCP application layer with an RFC 9728 protected-resource-metadata pointer, not by Cloud Run
IAM/ingress. This distinction matters because the two failure modes look superficially similar
(both "the request didn't go through") but mean opposite things: a 403 from IAM/ingress means the
request never reached FastMCP at all -- the OAuth gate was never exercised, and could be
completely broken without this check ever noticing. Only a 401 carrying a WWW-Authenticate
header with a `resource_metadata="<url>"` pointer -- one that itself resolves to real OAuth
authorization-server metadata -- proves the rejection happened in the layer that will eventually
also accept a valid bearer token.

This script is reused unchanged against the throwaway spike (plan 14-06), the real service
(plan 14-08), and the induced-outage drill (plan 14-09) -- `--expect-unreachable` selects the
latter's inverted assertion (the service must NOT still be answering as if healthy).

Usage:
    uv run python scripts/verify_oauth_gate.py <base_url>
    uv run python scripts/verify_oauth_gate.py <base_url> --expect-unreachable
"""
from __future__ import annotations

import argparse
import re

import httpx

INVALID_PROBE_TOKEN = "invalid-probe-token"

RESOURCE_METADATA_RE = re.compile(r'resource_metadata="([^"]+)"')

INIT_BODY = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "verify_oauth_gate", "version": "1"},
    },
}

REQUEST_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def _www_authenticate(resp: httpx.Response) -> str | None:
    for name, value in resp.headers.items():
        if name.lower() == "www-authenticate":
            return value
    return None


def _mcp_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/mcp"


def check_gate(base_url: str, client: httpx.Client) -> list[str]:
    """Returns an empty list on PASS. Each string in a non-empty list is one distinct failure."""
    failures: list[str] = []
    url = _mcp_url(base_url)

    # --- Probe 1: no Authorization header at all ---
    resp = client.post(url, json=INIT_BODY, headers=REQUEST_HEADERS)
    print(f"[no-auth] POST {url} -> {resp.status_code}")

    if resp.status_code == 403:
        failures.append(
            f"got 403 from {url} with no Authorization header -- this is Cloud Run IAM or "
            "ingress blocking the request before it ever reached FastMCP, the wrong failure mode"
        )
    elif resp.status_code == 200:
        failures.append(
            "UNAUTHENTICATED REQUEST WAS ACCEPTED: got 200 with no Authorization header"
        )
    elif resp.status_code == 401:
        www_auth = _www_authenticate(resp)
        if not www_auth:
            failures.append(
                f"got 401 from {url} but no WWW-Authenticate header was present"
            )
        elif not www_auth.strip().lower().startswith("bearer"):
            failures.append(
                f"WWW-Authenticate header did not start with 'Bearer': {www_auth!r}"
            )
        else:
            match = RESOURCE_METADATA_RE.search(www_auth)
            if not match:
                failures.append(
                    f"WWW-Authenticate header had no resource_metadata pointer: {www_auth!r}"
                )
            else:
                metadata_url = match.group(1)
                print(f"[resource_metadata] {metadata_url}")
                meta_resp = client.get(metadata_url)
                if meta_resp.status_code != 200:
                    failures.append(
                        f"resource metadata URL {metadata_url} returned "
                        f"{meta_resp.status_code}, expected 200"
                    )
                else:
                    meta_json = meta_resp.json()
                    auth_servers = meta_json.get("authorization_servers") or []
                    if not auth_servers:
                        failures.append(
                            f"resource metadata at {metadata_url} had an empty "
                            "authorization_servers list"
                        )
                    else:
                        as_base = str(auth_servers[0]).rstrip("/")
                        as_metadata_url = f"{as_base}/.well-known/oauth-authorization-server"
                        as_resp = client.get(as_metadata_url)
                        if as_resp.status_code != 200:
                            failures.append(
                                f"authorization server metadata URL {as_metadata_url} returned "
                                f"{as_resp.status_code}, expected 200"
                            )
                        else:
                            as_json = as_resp.json()
                            missing = [
                                key
                                for key in ("registration_endpoint", "authorization_endpoint")
                                if key not in as_json
                            ]
                            if missing:
                                failures.append(
                                    f"authorization server metadata at {as_metadata_url} is "
                                    f"missing required keys: {missing}"
                                )
    else:
        failures.append(
            f"got unexpected status {resp.status_code} from {url} with no Authorization header"
        )

    # --- Probe 2: an invalid bearer token must still be rejected with 401 ---
    invalid_headers = {**REQUEST_HEADERS, "Authorization": f"Bearer {INVALID_PROBE_TOKEN}"}
    invalid_resp = client.post(url, json=INIT_BODY, headers=invalid_headers)
    print(f"[invalid-bearer] POST {url} -> {invalid_resp.status_code}")
    if 200 <= invalid_resp.status_code < 300:
        failures.append(
            f"INVALID BEARER WAS ACCEPTED: got {invalid_resp.status_code} for an "
            f"Authorization: Bearer {INVALID_PROBE_TOKEN} probe"
        )
    elif invalid_resp.status_code != 401:
        failures.append(
            f"invalid bearer probe got unexpected status {invalid_resp.status_code}, expected 401"
        )

    return failures


def check_unreachable(base_url: str, client: httpx.Client) -> list[str]:
    """Returns an empty list when the service genuinely appears unreachable/down -- what an
    induced-outage drill (plan 14-09) requires. A non-empty list means the service is still
    answering as if healthy, which fails that drill."""
    url = _mcp_url(base_url)
    try:
        resp = client.post(url, json=INIT_BODY, headers=REQUEST_HEADERS)
    except httpx.ConnectError as exc:
        print(f"[unreachable-check] ConnectError: {exc}")
        return []

    print(f"[unreachable-check] POST {url} -> {resp.status_code}")

    if resp.status_code in (403, 404, 503):
        return []
    if resp.status_code == 401:
        if _www_authenticate(resp):
            return [
                f"service is still reachable: got 401 with a WWW-Authenticate header from {url}"
            ]
        return []
    if 200 <= resp.status_code < 300:
        return [f"service is still reachable: got {resp.status_code} from {url}"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Deployed Cloud Run base URL, e.g. https://idx-data-xyz.a.run.app")
    parser.add_argument(
        "--expect-unreachable",
        action="store_true",
        help="Assert the service is unreachable (induced-outage drill, plan 14-09) instead of "
        "asserting the OAuth gate is correctly enforced.",
    )
    args = parser.parse_args()

    # 30s absorbs a Cloud Run cold start plus a Neon wake-up.
    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        if args.expect_unreachable:
            failures = check_unreachable(args.base_url, client)
        else:
            failures = check_gate(args.base_url, client)

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
