"""engine/config.py -- OPS-08. Every runtime setting comes from outside version control.

D-06 locks the mechanism: a plain .env file with 600 permissions on the host, gitignored, no
age/sops and no OS keychain. IDX and KSEI endpoints require no credentials, so the secret
surface today is small -- the point is that the discipline exists before Phase 3 adds a
Postgres URL and Phase 8 adds an MCP token. Phase 3 has now added the Postgres URL. Phase 8
added no MCP token -- D-05/D-06 put both MCP servers on local stdio, where the process-spawn
boundary is the authentication and there is no credential to hold; it added the two journal
lock/CAS tuning fields below instead. Phase 14 adds the fields idx-data's http transport needs
on Cloud Run (mcp_transport onward, below). Phase 16 adds the journal repo/branch fields and
repurposes github_token as idx-journal's GraphQLBackend PAT on Cloud Run.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ENV_FILE = Path(".env")
REQUIRED_MODE_MASK = 0o077  # D-06: no group/other bits


class Settings(BaseSettings):
    """Typed, frozen runtime configuration, read from a gitignored .env with an IDX_ prefix.

    egress_label is REQUIRED and non-secret: a human label for the network identity this
    process is running from ("operator-macbook", "hetzner-cx22-fsn1", "hetzner-cx22-sin"),
    stamped into every Spike 1 log line so the hosting decision in 02-05 is recorded with the
    evidence it was made from (roadmap success criterion 1). It is required precisely so that
    a host with no .env fails at startup instead of producing unattributable evidence.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="IDX_",
        extra="forbid",
        frozen=True,
    )

    egress_label: str  # REQUIRED. IDX_EGRESS_LABEL
    base_url: str = "https://www.idx.co.id"  # IDX_BASE_URL
    pace_min_seconds: float = 2.0  # IDX_PACE_MIN_SECONDS
    pace_max_seconds: float = 5.0  # IDX_PACE_MAX_SECONDS
    ssh_key_path: Path | None = None  # IDX_SSH_KEY_PATH
    # IDX_GITHUB_TOKEN -- fine-grained PAT (Contents RW on journal_github_repo) used by
    # idx-journal's GraphQLBackend on Cloud Run (Phase 16); arrives via
    # --set-secrets, never plaintext (CLOUD-06). Unused on the Mac.
    github_token: SecretStr | None = None

    # No default value on purpose -- an unset DSN must fail at the call site rather than
    # silently connecting to some other database.
    postgres_dsn: SecretStr | None = None  # IDX_POSTGRES_DSN
    postgres_test_dsn: SecretStr | None = None  # IDX_POSTGRES_TEST_DSN, disposable test database
    # docker-compose.yml interpolates this directly for POSTGRES_PASSWORD -- it is declared
    # here (not just left to Compose's own .env loading) because Settings' env_prefix="IDX_"
    # combined with extra="forbid" would otherwise raise `extra_forbidden` the moment an
    # operator uncomments this line in their local .env, per .env.example's own instructions.
    # Python code never reads this field; only the DSN fields above are used at the call site.
    postgres_password: SecretStr | None = None  # IDX_POSTGRES_PASSWORD, docker compose only

    # Phase 13 / CLOUD-04, CLOUD-05: Neon cutover. Two strings, not one, because Neon exposes
    # both and they are not interchangeable. The UNPOOLED (direct) endpoint is for one-time
    # session-consistency-requiring operations -- pg_dump/pg_restore, CREATE INDEX CONCURRENTLY.
    # The POOLED (-pooler, PgBouncer transaction mode) endpoint is for everyday
    # engine.etl.db.connect() traffic once the cutover is reconciled. No defaults on purpose:
    # an unset Neon DSN must fail at the call site, never silently fall back to the local
    # docker-compose Postgres, which is exactly the mistake that would make a "successful"
    # migration verification meaningless.
    neon_dsn_unpooled: SecretStr | None = None  # IDX_NEON_DSN_UNPOOLED
    neon_dsn_pooled: SecretStr | None = None  # IDX_NEON_DSN_POOLED
    # 03-03: scratch directory for archives/PDFs that must never be committed (GOV-02 --
    # .zip/.pdf/.xlsx are forbidden extensions). Gitignored. Only extracted, truncated
    # text/HTML/XML derived from what lands here is ever written into engine/tests/fixtures/.
    raw_data_dir: Path = Path("var/raw")  # IDX_RAW_DATA_DIR

    # Phase 8 / D-03: idx-journal serialises its git write critical section behind an advisory
    # flock. `journal_lock_timeout_seconds` bounds how long a writer waits for the lock before
    # giving up (an interactive tool call must fail loudly, never hang);
    # `journal_cas_max_attempts` bounds the re-read-and-retry loop after a compare-and-swap
    # conflict. Both are deliberately small -- the phase goal is "fails loudly rather than
    # silently overwriting", not "eventually succeeds".
    journal_lock_timeout_seconds: float = 5.0  # IDX_JOURNAL_LOCK_TIMEOUT_SECONDS
    journal_cas_max_attempts: int = 3  # IDX_JOURNAL_CAS_MAX_ATTEMPTS

    # Phase 14 / CLOUD-01, CLOUD-02, CLOUD-06: idx-data over streamable HTTP on Cloud Run.
    # stdio (the default) needs none of these -- the local .mcp.json path is unchanged. Under
    # http every field except the kv-table name is required and is checked by
    # mcp_servers.idx_data.auth.build_auth, never defaulted. On Cloud Run the four SecretStr
    # fields below arrive through `--set-secrets` (Secret Manager), never `--set-env-vars`.
    mcp_transport: Literal["stdio", "http"] = "stdio"  # IDX_MCP_TRANSPORT
    # IDX_MCP_BASE_URL: public https://...run.app root, no /mcp suffix
    mcp_base_url: str | None = None
    # IDX_GITHUB_OAUTH_CLIENT_ID: public identifier, not secret
    github_oauth_client_id: str | None = None
    github_oauth_client_secret: SecretStr | None = None  # IDX_GITHUB_OAUTH_CLIENT_SECRET
    mcp_jwt_signing_key: SecretStr | None = None  # IDX_MCP_JWT_SIGNING_KEY
    # IDX_MCP_STORAGE_ENCRYPTION_KEY: a Fernet key
    mcp_storage_encryption_key: SecretStr | None = None
    # IDX_MCP_ALLOWED_GITHUB_IDS: comma-separated numeric GitHub user ids
    mcp_allowed_github_ids: str | None = None
    mcp_oauth_kv_table: str = "mcp_oauth_kv"  # IDX_MCP_OAUTH_KV_TABLE

    # Phase 16 / JRNL-11: repository and branch idx-journal's GraphQLBackend reads and commits to.
    journal_github_repo: str = "Vegant12/vinn"  # IDX_JOURNAL_GITHUB_REPO
    journal_github_branch: str = "main"  # IDX_JOURNAL_GITHUB_BRANCH

    # Phase 26 / DELIV-08, DELIV-09: CI list-only bearer token (hex sha-256 only, never the
    # token) and the push channel settings consumed by the push sender.
    mcp_ci_token_sha256: str | None = None  # IDX_MCP_CI_TOKEN_SHA256
    push_channel: Literal["ntfy", "telegram", "none"] = "none"  # IDX_PUSH_CHANNEL
    ntfy_topic: SecretStr | None = None  # IDX_NTFY_TOPIC
    telegram_bot_token: SecretStr | None = None  # IDX_TELEGRAM_BOT_TOKEN
    telegram_chat_id: SecretStr | None = None  # IDX_TELEGRAM_CHAT_ID


def assert_env_file_permissions(path: Path) -> None:
    """D-06: the .env is plaintext, so file mode is the entire mitigation. Refuse a
    group/world-readable file rather than accepting it silently."""
    if os.name != "posix" or not path.exists():
        return
    mode = path.stat().st_mode & 0o777
    if mode & REQUIRED_MODE_MASK:
        raise PermissionError(
            f"{path} is mode {mode:04o}; it is plaintext and must not be group/world readable. "
            f"Fix with: chmod 600 {path}"
        )


def load_settings(env_file: Path | None = None) -> Settings:
    """Load Settings from `env_file` (default DEFAULT_ENV_FILE), enforcing D-06's file-mode
    gate before pydantic-settings ever reads the file."""
    target = env_file if env_file is not None else DEFAULT_ENV_FILE
    assert_env_file_permissions(target)
    return Settings(_env_file=target)  # type: ignore[call-arg]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # tests must call get_settings.cache_clear()
    return load_settings()
