"""scripts/provision_cloud_run_db_role.py -- Phase 14, CLOUD-06.

This is the enforcement of the roadmap goal's "read-only" cloud server: it creates or rotates
the `idx_data_ro` login role on Neon. The role has SELECT on every public table (including
future ones, via ALTER DEFAULT PRIVILEGES), and DML (SELECT/INSERT/UPDATE/DELETE) only on the
FastMCP OAuth key-value tables `mcp_oauth_kv` and `mcp_oauth_kv_journal`, which this script
pre-creates because the role itself has no CREATE privilege. A cloud-side bug or a leaked
Cloud Run credential can therefore never corrupt VINN's market data or theses -- it can only
read them, and can only ever write into its own OAuth state tables.

It then pushes the role's POOLED DSN into GCP Secret Manager (default secret name
`vinn-idx-data-postgres-dsn`), via stdin only -- never argv, never a log line, never a print.
The password is `secrets.token_urlsafe(32)`, generated in-process. It never appears in a
printed line, an argv element, or a file. Re-running this script IS rotation: ALTER ROLE sets a
new password, and a new secret version is added. Run
`uv run python scripts/deploy_cloud_run.py restart idx-data` afterwards, because `:latest` is
resolved once, at container start, not continuously.

The kv tables are FastMCP-owned OAuth state (the OAuthProxy `client_storage` backend, per
14-01), not VINN application data. They deliberately live outside `infra/schema.sql` and hold
nothing the engine ever reads.

CLI:
    uv run python scripts/provision_cloud_run_db_role.py --project <gcp-project-id>
        Full provisioning: create-or-rotate the role, grants, kv tables, DSN secret.
    uv run python scripts/provision_cloud_run_db_role.py --check --project <gcp-project-id>
        Reads the current secret value (never echoed), connects with it, and proves live that
        writes to VINN tables are refused.
    uv run python scripts/provision_cloud_run_db_role.py --drop-spike-table
        Drops the throwaway spike's kv table -- used by plan 14-07's teardown of
        `vinn-oauth-spike` (D-07).
"""
from __future__ import annotations

import argparse
import secrets
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

from engine.config import load_settings

ROLE = "idx_data_ro"
DEFAULT_SECRET_NAME = "vinn-idx-data-postgres-dsn"
# The spike table was torn down 2026-09-28 (14-07), so re-provisioning must not recreate it.
# `mcp_oauth_kv_journal` is Phase 16 D-11: OAuth bookkeeping only; no journal data in Postgres.
KV_TABLES: tuple[str, ...] = ("mcp_oauth_kv", "mcp_oauth_kv_journal", "mcp_oauth_kv_journal_ro")
SPIKE_KV_TABLE = "mcp_oauth_kv_spike"

# The py-key-value-aio PostgreSQLStore DDL (must match byte-for-byte -- the store runs with
# auto_create=False, so this script is the only thing that ever creates these tables).
_KV_TABLE_DDL = (
    "collection TEXT NOT NULL, key TEXT NOT NULL, value JSONB NOT NULL, "
    "ttl DOUBLE PRECISION, created_at TIMESTAMPTZ, expires_at TIMESTAMPTZ, "
    "PRIMARY KEY (collection, key)"
)


def role_dsn(pooled_dsn: str, role: str, password: str) -> str:
    """Substitute `role`/`password` as the DSN's credentials, keeping the pooled endpoint host,
    port, path and query string byte-identical. Raises ValueError if the host does not look
    like the pooled (`-pooler`) endpoint -- Cloud Run must never use the unpooled/direct one."""
    parsed = urlsplit(pooled_dsn)
    hostname = parsed.hostname or ""
    if "-pooler" not in hostname:
        raise ValueError(
            f"pooled DSN host {hostname!r} does not contain '-pooler' -- Cloud Run must use "
            "the pooled Neon endpoint, never the direct/unpooled one"
        )
    netloc = f"{role}:{password}@{hostname}"
    if parsed.port is not None:
        netloc += f":{parsed.port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))


def role_statement(*, exists: bool, role: str, password: str) -> sql.Composable:
    """CREATE ROLE (new) or ALTER ROLE (rotation) with LOGIN and the given password. Rendered
    exclusively via psycopg.sql -- DDL cannot take bound parameters, so the identifier is a
    sql.Identifier and the password a sql.Literal, never an f-string into SQL text."""
    verb = "ALTER" if exists else "CREATE"
    return sql.SQL(f"{verb} ROLE {{}} WITH LOGIN PASSWORD {{}}").format(
        sql.Identifier(role), sql.Literal(password)
    )


def _create_table_statement(table: str) -> sql.Composable:
    return sql.SQL(f"CREATE TABLE IF NOT EXISTS {{}} ({_KV_TABLE_DDL})").format(
        sql.Identifier(table)
    )


def _create_index_statement(table: str) -> sql.Composable:
    index_name = f"idx_{table}_expires_at"
    return sql.SQL(
        "CREATE INDEX IF NOT EXISTS {} ON {}(expires_at) WHERE expires_at IS NOT NULL"
    ).format(sql.Identifier(index_name), sql.Identifier(table))


def provisioning_statements(
    *,
    role: str,
    database: str,
    kv_tables: tuple[str, ...],
    password: str | None = None,  # noqa: ARG001 -- role_statement() carries the password; kept
    # in this signature only so callers don't need two different keyword sets for the two
    # provisioning functions.
) -> list[sql.Composable]:
    """Every provisioning statement EXCEPT the role statement itself (produced separately by
    `role_statement`, since only the caller knows whether the role already exists). In order:
    GRANT CONNECT, GRANT USAGE, per-kv-table CREATE TABLE + CREATE INDEX, the two broad SELECT
    grants, then per-kv-table DML grants."""
    statements: list[sql.Composable] = [
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(database), sql.Identifier(role)
        ),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)),
    ]
    for table in kv_tables:
        statements.append(_create_table_statement(table))
        statements.append(_create_index_statement(table))
    statements.append(
        sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(sql.Identifier(role))
    )
    statements.append(
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {}"
        ).format(sql.Identifier(role))
    )
    for table in kv_tables:
        statements.append(
            sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO {}").format(
                sql.Identifier(table), sql.Identifier(role)
            )
        )
    return statements


def secret_write_argv(secret: str, project: str, *, exists: bool) -> list[str]:
    if exists:
        return [
            "gcloud",
            "secrets",
            "versions",
            "add",
            secret,
            f"--project={project}",
            "--data-file=-",
        ]
    return [
        "gcloud",
        "secrets",
        "create",
        secret,
        f"--project={project}",
        "--replication-policy=automatic",
        "--data-file=-",
    ]


def _secret_describe_argv(secret: str, project: str) -> list[str]:
    return ["gcloud", "secrets", "describe", secret, f"--project={project}"]


def _secret_exists(secret: str, project: str) -> bool:
    result = subprocess.run(
        _secret_describe_argv(secret, project), capture_output=True, text=True
    )
    return result.returncode == 0


def _role_exists(conn: psycopg.Connection, role: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %(r)s", {"r": role})
        return cur.fetchone() is not None


def _current_database(conn: psycopg.Connection) -> str:
    with conn.cursor() as cur:
        cur.execute("SELECT current_database()")
        row = cur.fetchone()
        return str(row[0]) if row else ""


def check_read_only(conn: psycopg.Connection) -> list[str]:
    """Live probe: SELECT on ohlcv must succeed; INSERT into ohlcv and CREATE TABLE must each
    raise psycopg.errors.InsufficientPrivilege. Returns [] iff every probe behaved as expected;
    otherwise one failure string per probe that behaved unexpectedly (an unexpected exception on
    the SELECT probe, or an unexpected success on either write probe)."""
    failures: list[str] = []

    with conn.cursor() as cur:
        try:
            cur.execute("SELECT 1 FROM ohlcv LIMIT 1")
        except Exception as exc:  # noqa: BLE001 -- report, don't swallow
            failures.append(f"SELECT on ohlcv failed unexpectedly: {exc}")

    with conn.cursor() as cur:
        try:
            cur.execute("INSERT INTO ohlcv DEFAULT VALUES")
        except psycopg.errors.InsufficientPrivilege:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append(f"INSERT probe raised an unexpected error: {exc}")
        else:
            failures.append("INSERT into ohlcv unexpectedly succeeded -- role is not read-only")

    with conn.cursor() as cur:
        try:
            cur.execute("CREATE TABLE zz_idx_data_ro_probe (id int)")
        except psycopg.errors.InsufficientPrivilege:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append(f"CREATE TABLE probe raised an unexpected error: {exc}")
        else:
            failures.append("CREATE TABLE unexpectedly succeeded -- role has CREATE privilege")

    return failures


def _provision(project: str, secret_name: str) -> int:
    settings = load_settings()
    if settings.neon_dsn_unpooled is None or settings.neon_dsn_pooled is None:
        raise ValueError(
            "IDX_NEON_DSN_UNPOOLED and IDX_NEON_DSN_POOLED must both be set in .env before "
            "provisioning the Cloud Run DB role."
        )

    admin_dsn = settings.neon_dsn_unpooled.get_secret_value()
    conn = psycopg.connect(admin_dsn, autocommit=True)
    try:
        role_already_exists = _role_exists(conn, ROLE)
        database = _current_database(conn)
        password = secrets.token_urlsafe(32)

        with conn.cursor() as cur:
            cur.execute(role_statement(exists=role_already_exists, role=ROLE, password=password))
        for statement in provisioning_statements(
            role=ROLE, database=database, kv_tables=KV_TABLES
        ):
            with conn.cursor() as cur:
                cur.execute(statement)
    finally:
        conn.close()

    pooled_dsn = settings.neon_dsn_pooled.get_secret_value()
    runtime_dsn = role_dsn(pooled_dsn, ROLE, password)

    secret_already_exists = _secret_exists(secret_name, project)
    argv = secret_write_argv(secret_name, project, exists=secret_already_exists)
    try:
        subprocess.run(argv, input=runtime_dsn, text=True, check=True, capture_output=True)
    except Exception as exc:
        raise RuntimeError(
            "role password rotated but secret write failed -- re-run this script; the Mac "
            "pipeline is unaffected (it uses the owner DSN)"
        ) from exc

    verb = "rotated" if role_already_exists else "created"
    print(f"OK: role {ROLE!r} {verb}; secret {secret_name!r} written")
    print("Run: uv run python scripts/deploy_cloud_run.py restart idx-data")
    return 0


def _check(project: str, secret_name: str) -> int:
    result = subprocess.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "access",
            "latest",
            f"--secret={secret_name}",
            f"--project={project}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    runtime_dsn = result.stdout.strip()
    conn = psycopg.connect(runtime_dsn, autocommit=True)
    try:
        failures = check_read_only(conn)
    finally:
        conn.close()

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("PASS: idx_data_ro is read-only on VINN tables")
    return 0


def _drop_spike_table() -> int:
    settings = load_settings()
    if settings.neon_dsn_unpooled is None:
        raise ValueError("IDX_NEON_DSN_UNPOOLED must be set in .env to drop the spike kv table.")
    conn = psycopg.connect(settings.neon_dsn_unpooled.get_secret_value(), autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(SPIKE_KV_TABLE)))
    finally:
        conn.close()
    print(f"OK: dropped {SPIKE_KV_TABLE!r} if it existed")
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="provision_cloud_run_db_role.py",
        description=(
            "Phase 14 CLOUD-06: create-or-rotate the idx_data_ro read-only Neon role, its kv "
            "tables, and the Secret Manager DSN secret."
        ),
    )
    parser.add_argument("--project", default=None, help="GCP project id")
    parser.add_argument(
        "--secret-name", default=DEFAULT_SECRET_NAME, help="Secret Manager secret name"
    )
    parser.add_argument(
        "--check", action="store_true", help="probe the current secret's role for read-only-ness"
    )
    parser.add_argument(
        "--drop-spike-table",
        action="store_true",
        help="drop the throwaway spike's kv table (plan 14-07 teardown)",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])

    if args.drop_spike_table:
        return _drop_spike_table()

    if args.project is None:
        raise ValueError("--project is required unless --drop-spike-table is given")

    if args.check:
        return _check(args.project, args.secret_name)

    return _provision(args.project, args.secret_name)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
