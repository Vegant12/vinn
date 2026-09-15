"""scripts/migrate_to_neon.py -- CLOUD-05, Phase 13.

Operator-run, one-time migration tool: dumps the local Postgres database and restores it into
Neon, then proves the cutover with a per-table row-count reconciliation.

`pg_restore`'s exit code is explicitly NOT accepted as proof the migration succeeded
(13-RESEARCH.md Pitfall 2: `pg_restore` can exit 0 having silently skipped statements). The
only accepted proof is `--verify-only`'s independent, non-derived per-table row-count diff
between the local database and Neon, which exits non-zero on any mismatch.

Not wired into CI -- this is an operator-run tool, invoked by hand once the Neon project
exists, never on a schedule or in a pipeline.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from engine.config import Settings, load_settings

DEFAULT_DUMP_PATH = Path("var/neon/vinn.dump")  # gitignored (var/ is already gitignored)

ROW_COUNT_SQL = """
SELECT
    table_name,
    (xpath('/row/cnt/text()', xml_count))[1]::text::bigint AS exact_row_count
FROM (
    SELECT
        table_name,
        query_to_xml(format('SELECT count(*) AS cnt FROM %I.%I', table_schema, table_name),
                     false, true, '') AS xml_count
    FROM information_schema.tables
    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
) t
ORDER BY table_name;
"""


def resolve_local_dsn(settings: Settings) -> str:
    """Fail loudly on an unset local DSN -- never fall back to a default database."""
    if settings.postgres_dsn is None:
        raise ValueError(
            "IDX_POSTGRES_DSN is not set. Set it in .env (or the environment) before running "
            "the Neon migration -- there is deliberately no default database to fall back to."
        )
    return settings.postgres_dsn.get_secret_value()


def resolve_neon_dsn(settings: Settings) -> str:
    """Fail loudly on an unset or wrong-shaped Neon DSN.

    pg_dump/pg_restore need the UNPOOLED endpoint for session consistency -- the -pooler
    endpoint runs PgBouncer in transaction mode and cannot give a restore the session
    consistency it requires (T-13-04).
    """
    if settings.neon_dsn_unpooled is None:
        raise ValueError(
            "IDX_NEON_DSN_UNPOOLED is not set. pg_dump/pg_restore need the UNPOOLED Neon "
            "endpoint -- the -pooler endpoint runs PgBouncer in transaction mode and cannot "
            "give the session consistency a restore requires."
        )
    dsn = settings.neon_dsn_unpooled.get_secret_value()
    if "-pooler." in dsn:
        raise ValueError(
            "IDX_NEON_DSN_UNPOOLED looks like the POOLED endpoint (contains '-pooler.'). "
            "Use the direct/unpooled connection string."
        )
    return dsn


def conninfo_to_pg_env(dsn: str) -> dict[str, str]:
    """Map a DSN to libpq environment variables so the password NEVER reaches argv (visible
    in `ps`). T-13-02's mitigation."""
    info = conninfo_to_dict(dsn)
    env: dict[str, str] = {}

    key_map = {
        "host": "PGHOST",
        "port": "PGPORT",
        "user": "PGUSER",
        "password": "PGPASSWORD",
        "dbname": "PGDATABASE",
        "sslmode": "PGSSLMODE",
    }
    for info_key, env_key in key_map.items():
        value = info.get(info_key)
        if value is not None:
            env[env_key] = str(value)

    host = info.get("host")
    if "PGSSLMODE" not in env and isinstance(host, str) and host.endswith(".neon.tech"):
        env["PGSSLMODE"] = "require"

    env["PGCONNECT_TIMEOUT"] = "15"
    return env


def run_pg_tool(args: list[str], *, pg_env: dict[str, str]) -> str:
    """Run a pg_dump/pg_restore invocation with connection info entirely in the environment --
    never in argv, which is world-readable via `ps`."""
    result = subprocess.run(
        args, check=True, capture_output=True, text=True, env={**os.environ, **pg_env}
    )
    return result.stdout.strip()


def dump_local(dump_path: Path, *, pg_env: dict[str, str]) -> Path:
    """pg_dump the local database into a custom-format archive at `dump_path`."""
    dump_path.parent.mkdir(parents=True, exist_ok=True)
    run_pg_tool(
        [
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            f"--file={dump_path}",
        ],
        pg_env=pg_env,
    )
    return dump_path


def restore_neon(dump_path: Path, *, pg_env: dict[str, str]) -> None:
    """Restore `dump_path` into Neon.

    --single-transaction --exit-on-error is mandatory (13-RESEARCH.md Pitfall 2 mitigation):
    without them, pg_restore can exit 0 having silently skipped statements it failed to apply,
    leaving a partially-restored database that looks like a clean success.

    Unlike pg_dump, pg_restore has no default "connect using PGDATABASE" mode -- without
    -d/--dbname it just parses the archive and demands -f instead, refusing to connect at all
    ("one of -d/--dbname and -f/--file must be specified"). --dbname here is only ever the bare
    database name pulled from pg_env (e.g. "neondb"), never a full conninfo/DSN string, so the
    password still only ever reaches pg_restore via PGPASSWORD in the environment, never argv
    (T-13-27 / test_password_never_reaches_argv).
    """
    run_pg_tool(
        [
            "pg_restore",
            "--dbname",
            pg_env["PGDATABASE"],
            "--clean",
            "--if-exists",
            "--single-transaction",
            "--exit-on-error",
            "--no-owner",
            "--no-privileges",
            str(dump_path),
        ],
        pg_env=pg_env,
    )


def row_counts(dsn: str) -> dict[str, int]:
    """Per-table exact row counts for every base table in the `public` schema."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        rows = conn.execute(ROW_COUNT_SQL).fetchall()
    return {table_name: int(count) for table_name, count in rows}


def diff_counts(
    local: dict[str, int], neon: dict[str, int]
) -> list[tuple[str, int | None, int | None]]:
    """One tuple per table that disagrees or is present on only one side. `[]` iff the two
    dicts are exactly equal."""
    mismatches: list[tuple[str, int | None, int | None]] = []
    for table in sorted(set(local) | set(neon)):
        local_count = local.get(table)
        neon_count = neon.get(table)
        if local_count != neon_count:
            mismatches.append((table, local_count, neon_count))
    return mismatches


def format_report(local: dict[str, int], neon: dict[str, int]) -> str:
    """Fixed-width `table_name | local | neon | match` report, plus a TOTAL line."""
    tables = sorted(set(local) | set(neon))
    header = f"{'table_name':30} {'local':>10} {'neon':>10} {'match':>8}"
    lines = [header, "-" * len(header)]
    for table in tables:
        local_count = local.get(table)
        neon_count = neon.get(table)
        match = "OK" if local_count == neon_count else "MISMATCH"
        lines.append(
            f"{table:30} {('-' if local_count is None else local_count):>10} "
            f"{('-' if neon_count is None else neon_count):>10} {match:>8}"
        )
    total_local = sum(local.values())
    total_neon = sum(neon.values())
    lines.append(f"TOTAL local={total_local} neon={total_neon}")
    return "\n".join(lines)


def _fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def _verify(local_dsn: str, neon_dsn: str) -> int:
    local = row_counts(local_dsn)
    neon = row_counts(neon_dsn)
    print(format_report(local, neon))
    mismatches = diff_counts(local, neon)
    if mismatches:
        return _fail(f"{len(mismatches)} table(s) do not reconcile")
    total = sum(local.values())
    print(f"OK: all {len(local)} tables reconcile ({total} rows)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Migrate the local Postgres database to Neon and reconcile row counts. "
            "pg_restore's exit code is not accepted as proof of success -- only "
            "--verify-only's independent row-count diff is."
        )
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--dump", action="store_true", help="pg_dump the local database")
    mode_group.add_argument("--restore", action="store_true", help="pg_restore into Neon")
    mode_group.add_argument(
        "--verify-only",
        action="store_true",
        help="read-only: print a per-table row-count diff and exit non-zero on any mismatch",
    )
    mode_group.add_argument(
        "--all", action="store_true", help="dump, then restore, then verify"
    )
    parser.add_argument(
        "--dump-path",
        type=Path,
        default=DEFAULT_DUMP_PATH,
        help=f"path to the dump file (default: {DEFAULT_DUMP_PATH})",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    local_dsn = resolve_local_dsn(settings)

    if args.verify_only:
        neon_dsn = resolve_neon_dsn(settings)
        return _verify(local_dsn, neon_dsn)

    if args.dump:
        pg_env = conninfo_to_pg_env(local_dsn)
        dump_local(args.dump_path, pg_env=pg_env)
        print(f"OK: dumped local database to {args.dump_path}")
        return 0

    if args.restore:
        neon_dsn = resolve_neon_dsn(settings)
        pg_env = conninfo_to_pg_env(neon_dsn)
        restore_neon(args.dump_path, pg_env=pg_env)
        print(f"OK: restored {args.dump_path} into Neon")
        return 0

    # --all
    neon_dsn = resolve_neon_dsn(settings)
    local_pg_env = conninfo_to_pg_env(local_dsn)
    neon_pg_env = conninfo_to_pg_env(neon_dsn)
    dump_local(args.dump_path, pg_env=local_pg_env)
    restore_neon(args.dump_path, pg_env=neon_pg_env)
    return _verify(local_dsn, neon_dsn)


if __name__ == "__main__":
    raise SystemExit(main())
