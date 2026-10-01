"""mcp_servers/_common/client_storage.py -- Phase 14 / CLOUD-01, CLOUD-02, CLOUD-06.

This is the ONE deliberate, narrow exception to db.py's DSVC-04 "nothing survives in module
state" rule. It persists `OAuthProxy`'s client registrations and upstream-token mappings to
Postgres, so they survive Cloud Run cold starts, and it holds no market data -- only OAuth
client/token bookkeeping, at rest under a completely separate table (`mcp_oauth_kv` by
default) from every DSVC-0x market-data table. Rows are Fernet-encrypted at rest: the value
column never holds plaintext client secrets or token mappings, only ciphertext produced from
`IDX_MCP_STORAGE_ENCRYPTION_KEY`.

The table is pre-created by `scripts/provision_cloud_run_db_role.py`, so `auto_create=False`
here and the read-only role idx-data otherwise runs under never needs CREATE privilege -- a
missing table fails loudly (T-14-03) instead of the store silently attempting DDL under a role
that shouldn't have it.

The asyncpg pool is sized and configured for Neon's `-pooler` endpoint specifically:
Neon's pooler is PgBouncer in transaction mode, which does not support server-side prepared
statements across requests, so `statement_cache_size=0` is mandatory (asyncpg's default
prepared-statement cache would otherwise silently break under connection reuse). `min_size=0`
lets the pool sit fully idle between the rare OAuth dance/token-refresh calls this module
serves -- unlike idx-data's market-data pool in db.py, which is opened once per lifespan and
used on every tool call.
"""
from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
from cryptography.fernet import Fernet
from key_value.aio.stores.postgresql import PostgreSQLStore
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper

from engine.config import Settings
from engine.etl.db import resolve_dsn

# Neon DSNs commonly carry channel_binding=require. asyncpg treats unrecognized query
# parameters as Postgres server settings rather than libpq connection options, so this one
# param reaching asyncpg's connect() causes "unrecognized configuration parameter" at connect
# time. Strip it; sslmode is left alone (asyncpg understands sslmode itself).
_ASYNCPG_UNSUPPORTED_QUERY_PARAMS = frozenset({"channel_binding"})


def asyncpg_dsn(dsn: str) -> str:
    """Drop query params asyncpg would forward as server settings (Neon's channel_binding)."""
    parts = urlsplit(dsn)
    kept = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key not in _ASYNCPG_UNSUPPORTED_QUERY_PARAMS
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))


class NeonPooledKVBackend(PostgreSQLStore):
    """PostgreSQLStore whose lazily-created asyncpg pool is safe for Neon's -pooler endpoint."""

    async def _create_pool(self) -> asyncpg.Pool:
        assert self._url is not None
        return await asyncpg.create_pool(self._url, min_size=0, max_size=2, statement_cache_size=0)


def build_client_storage(settings: Settings) -> FernetEncryptionWrapper:
    """Build the Fernet-encrypted, Neon-backed AsyncKeyValue for GitHubProvider's client_storage.

    Opens no connection itself -- PostgreSQLStore's asyncpg pool is created lazily on first
    use, so calling this at startup (build_auth's job) never blocks on a database round trip.
    """
    if settings.mcp_storage_encryption_key is None:
        raise ValueError(
            "IDX_MCP_STORAGE_ENCRYPTION_KEY is not set. Set it before running an MCP service over "
            "http transport -- there is deliberately no default encryption key to fall back to."
        )
    backend = NeonPooledKVBackend(
        url=asyncpg_dsn(resolve_dsn(settings)),
        table_name=settings.mcp_oauth_kv_table,
        auto_create=False,
    )
    return FernetEncryptionWrapper(
        key_value=backend,
        fernet=Fernet(settings.mcp_storage_encryption_key.get_secret_value()),
    )
