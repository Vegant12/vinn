"""Tests for scripts/deploy_cloud_run.py and scripts/provision_cloud_run_db_role.py -- Phase 14,
CLOUD-01/CLOUD-02/CLOUD-06. Every test runs offline: subprocess.run, psycopg.connect and
secrets.token_urlsafe are monkeypatched wherever a subcommand's main path is exercised. No test
ever calls real gcloud or a real Postgres connection."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

DEPLOY_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "deploy_cloud_run.py"
_deploy_spec = importlib.util.spec_from_file_location("deploy_cloud_run", DEPLOY_SCRIPT)
assert _deploy_spec and _deploy_spec.loader
dcr: Any = importlib.util.module_from_spec(_deploy_spec)
sys.modules[_deploy_spec.name] = dcr
_deploy_spec.loader.exec_module(dcr)

PROVISION_SCRIPT = (
    Path(__file__).resolve().parents[2] / "scripts" / "provision_cloud_run_db_role.py"
)
_provision_spec = importlib.util.spec_from_file_location(
    "provision_cloud_run_db_role", PROVISION_SCRIPT
)
assert _provision_spec and _provision_spec.loader
pdb: Any = importlib.util.module_from_spec(_provision_spec)
sys.modules[_provision_spec.name] = pdb
_provision_spec.loader.exec_module(pdb)


# ---------------------------------------------------------------------------------------
# Task 1: scripts/deploy_cloud_run.py
# ---------------------------------------------------------------------------------------

FIXTURE_CONFIG: dict[str, Any] = {
    "project_id": "vinn",
    "project_number": "123456789012",
    "region": "us-west1",
    "runtime_service_account": "vinn-mcp-runtime@vinn.iam.gserviceaccount.com",
    "postgres_dsn_secret": "vinn-idx-data-postgres-dsn",
    "db_role": "idx_data_ro",
    "services": {
        "vinn-oauth-spike": {
            "module": "mcp_servers._oauth_spike.server",
            "secret_prefix": "vinn-spike",
            "github_oauth_client_id": "spike-client-id",
            "allowed_github_ids": "278754547",
            "oauth_kv_table": "mcp_oauth_kv_spike",
        },
        "idx-data": {
            "module": "mcp_servers.idx_data.server",
            "secret_prefix": "vinn-idx-data",
            "github_oauth_client_id": "idx-data-client-id",
            "allowed_github_ids": "278754547",
            "oauth_kv_table": "mcp_oauth_kv",
        },
        "idx-journal": {
            "module": "mcp_servers.idx_journal.server",
            "secret_prefix": "vinn-idx-journal",
            "github_oauth_client_id": "Ov23journaltest",
            "allowed_github_ids": "135119143",
            "oauth_kv_table": "mcp_oauth_kv_journal",
            "extra_secrets": {"IDX_GITHUB_TOKEN": "vinn-idx-journal-github-token"},
        },
    },
}


def _write_config(tmp_path: Path, cfg: dict[str, Any]) -> Path:
    path = tmp_path / "cloud_run.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def test_load_config_round_trips(tmp_path: Path) -> None:
    path = _write_config(tmp_path, FIXTURE_CONFIG)
    loaded = dcr.load_config(path)
    assert loaded == FIXTURE_CONFIG


def test_load_config_missing_top_level_key(tmp_path: Path) -> None:
    broken = {k: v for k, v in FIXTURE_CONFIG.items() if k != "region"}
    path = _write_config(tmp_path, broken)
    with pytest.raises(ValueError, match="region"):
        dcr.load_config(path)


def test_load_config_missing_service_key(tmp_path: Path) -> None:
    broken = json.loads(json.dumps(FIXTURE_CONFIG))
    del broken["services"]["idx-data"]["module"]
    path = _write_config(tmp_path, broken)
    with pytest.raises(ValueError, match="module"):
        dcr.load_config(path)


def test_base_url() -> None:
    assert (
        dcr.base_url(FIXTURE_CONFIG, "idx-data")
        == "https://idx-data-123456789012.us-west1.run.app"
    )


def test_build_env_exact_seven_keys() -> None:
    env = dcr.build_env(FIXTURE_CONFIG, "idx-data")
    assert env == {
        "IDX_MCP_TRANSPORT": "http",
        "IDX_MCP_MODULE": "mcp_servers.idx_data.server",
        "IDX_EGRESS_LABEL": "cloud-run-us-west1",
        "IDX_MCP_BASE_URL": "https://idx-data-123456789012.us-west1.run.app",
        "IDX_GITHUB_OAUTH_CLIENT_ID": "idx-data-client-id",
        "IDX_MCP_ALLOWED_GITHUB_IDS": "278754547",
        "IDX_MCP_OAUTH_KV_TABLE": "mcp_oauth_kv",
    }
    assert len(env) == 7


def test_build_env_allowed_github_ids_override() -> None:
    env = dcr.build_env(FIXTURE_CONFIG, "idx-data", allowed_github_ids_override="1")
    assert env["IDX_MCP_ALLOWED_GITHUB_IDS"] == "1"


def test_build_env_raises_on_empty_client_id() -> None:
    cfg = json.loads(json.dumps(FIXTURE_CONFIG))
    cfg["services"]["idx-data"]["github_oauth_client_id"] = ""
    with pytest.raises(ValueError, match="github_oauth_client_id"):
        dcr.build_env(cfg, "idx-data")


def test_secrets_flag() -> None:
    assert dcr.secrets_flag(FIXTURE_CONFIG, "vinn-oauth-spike") == (
        "--set-secrets=IDX_POSTGRES_DSN=vinn-idx-data-postgres-dsn:latest,"
        "IDX_GITHUB_OAUTH_CLIENT_SECRET=vinn-spike-github-oauth-client-secret:latest,"
        "IDX_MCP_JWT_SIGNING_KEY=vinn-spike-jwt-signing-key:latest,"
        "IDX_MCP_STORAGE_ENCRYPTION_KEY=vinn-spike-storage-encryption-key:latest"
    )


def test_secrets_flag_idx_data_has_no_extra_pairs() -> None:
    flag = dcr.secrets_flag(FIXTURE_CONFIG, "idx-data")
    assert flag.count("=") == 5  # flag prefix + 4 pairs
    assert "IDX_GITHUB_TOKEN" not in flag


def test_secrets_flag_idx_journal_appends_github_token() -> None:
    assert dcr.secrets_flag(FIXTURE_CONFIG, "idx-journal") == (
        "--set-secrets=IDX_POSTGRES_DSN=vinn-idx-data-postgres-dsn:latest,"
        "IDX_GITHUB_OAUTH_CLIENT_SECRET=vinn-idx-journal-github-oauth-client-secret:latest,"
        "IDX_MCP_JWT_SIGNING_KEY=vinn-idx-journal-jwt-signing-key:latest,"
        "IDX_MCP_STORAGE_ENCRYPTION_KEY=vinn-idx-journal-storage-encryption-key:latest,"
        "IDX_GITHUB_TOKEN=vinn-idx-journal-github-token:latest"
    )


@pytest.mark.parametrize(
    "extra",
    [
        {"github_token": "vinn-ok"},
        {"IDX_GITHUB_TOKEN": "Bad_Secret"},
        {"IDX_POSTGRES_DSN": "vinn-ok"},
    ],
)
def test_secrets_flag_rejects_malformed_extra_secrets(extra: dict[str, str]) -> None:
    cfg = json.loads(json.dumps(FIXTURE_CONFIG))
    cfg["services"]["idx-journal"]["extra_secrets"] = extra
    with pytest.raises(ValueError, match="extra_secrets"):
        dcr.secrets_flag(cfg, "idx-journal")


def test_build_env_idx_journal_refuses_empty_client_id() -> None:
    cfg = json.loads(json.dumps(FIXTURE_CONFIG))
    cfg["services"]["idx-journal"]["github_oauth_client_id"] = ""
    with pytest.raises(ValueError, match="github_oauth_client_id"):
        dcr.build_env(cfg, "idx-journal")


def test_build_env_idx_journal() -> None:
    env = dcr.build_env(FIXTURE_CONFIG, "idx-journal")
    assert len(env) == 7
    assert env["IDX_MCP_MODULE"] == "mcp_servers.idx_journal.server"
    assert env["IDX_MCP_OAUTH_KV_TABLE"] == "mcp_oauth_kv_journal"
    assert env["IDX_MCP_BASE_URL"] == "https://idx-journal-123456789012.us-west1.run.app"


def test_deploy_argv_idx_journal(tmp_path: Path) -> None:
    argv = dcr.deploy_argv(FIXTURE_CONFIG, "idx-journal", tmp_path / "env-vars.yaml")
    for element in ("--max-instances=1", "--min-instances=0", "--allow-unauthenticated", "--timeout=300"):
        assert element in argv
    assert not any(e.startswith(("--set-env-vars", "--update-env-vars")) for e in argv)
    assert any("IDX_GITHUB_TOKEN=vinn-idx-journal-github-token:latest" in e for e in argv)


def test_delete_argv_refuses_idx_journal() -> None:
    with pytest.raises(ValueError):
        dcr.delete_argv(FIXTURE_CONFIG, "idx-journal")


def test_real_config_declares_idx_journal() -> None:
    cfg = dcr.load_config(Path(__file__).resolve().parents[2] / "infra" / "cloud_run.json")
    svc = cfg["services"]["idx-journal"]
    assert svc["oauth_kv_table"] == "mcp_oauth_kv_journal"
    assert svc["extra_secrets"] == {"IDX_GITHUB_TOKEN": "vinn-idx-journal-github-token"}


def test_deploy_argv_contains_required_flags_and_excludes_forbidden_ones(tmp_path: Path) -> None:
    env_file = tmp_path / "env-vars.yaml"
    argv = dcr.deploy_argv(FIXTURE_CONFIG, "idx-data", env_file)

    required = [
        "gcloud",
        "run",
        "deploy",
        "idx-data",
        "--source",
        ".",
        "--project=vinn",
        "--region=us-west1",
        "--service-account=vinn-mcp-runtime@vinn.iam.gserviceaccount.com",
        "--allow-unauthenticated",
        "--min-instances=0",
        "--max-instances=1",
        "--cpu=1",
        "--memory=1Gi",
        "--cpu-boost",
        "--timeout=300",
        f"--env-vars-file={env_file}",
        dcr.secrets_flag(FIXTURE_CONFIG, "idx-data"),
        "--quiet",
    ]
    for element in required:
        assert element in argv, f"missing argv element: {element!r}"

    assert not any(e.startswith("--set-env-vars") for e in argv)
    assert not any(e.startswith("--update-env-vars") for e in argv)
    assert "--no-allow-unauthenticated" not in argv


def test_restart_argv() -> None:
    argv = dcr.restart_argv(FIXTURE_CONFIG, "idx-data", nonce="1727300000")
    assert argv == [
        "gcloud",
        "run",
        "services",
        "update",
        "idx-data",
        "--project=vinn",
        "--region=us-west1",
        "--update-env-vars=IDX_RESTART_NONCE=1727300000",
        "--quiet",
    ]


def test_ingress_argv_ends_with_ingress_flag() -> None:
    argv = dcr.ingress_argv(FIXTURE_CONFIG, "idx-data", "internal")
    assert argv[-1] == "--ingress=internal"


def test_ingress_argv_rejects_invalid_value() -> None:
    with pytest.raises(ValueError):
        dcr.ingress_argv(FIXTURE_CONFIG, "idx-data", "bogus")


def test_delete_argv_spike() -> None:
    argv = dcr.delete_argv(FIXTURE_CONFIG, "vinn-oauth-spike")
    assert argv == [
        "gcloud",
        "run",
        "services",
        "delete",
        "vinn-oauth-spike",
        "--project=vinn",
        "--region=us-west1",
        "--quiet",
    ]


def test_delete_argv_refuses_real_service() -> None:
    with pytest.raises(ValueError, match="idx-data"):
        dcr.delete_argv(FIXTURE_CONFIG, "idx-data")


def test_write_env_file_removed_after_deploy_even_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_path: dict[str, Path] = {}

    def fake_run(argv: list[str], check: bool, cwd: Path) -> None:  # noqa: ARG001
        for element in argv:
            if element.startswith("--env-vars-file="):
                captured_path["path"] = Path(element.split("=", 1)[1])
        raise RuntimeError("simulated deploy failure")

    monkeypatch.setattr(dcr.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="simulated deploy failure"):
        dcr._run_deploy(FIXTURE_CONFIG, "idx-data", None)

    assert "path" in captured_path
    assert not captured_path["path"].exists()


def test_write_env_file_format(tmp_path: Path) -> None:
    env = {"A": "value,with:special", "B": "plain"}
    path = dcr.write_env_file(env, tmp_path)
    content = path.read_text(encoding="utf-8")
    lines = [line for line in content.splitlines() if line]
    assert len(lines) == 2
    assert lines[0] == 'A: "value,with:special"'
    assert lines[1] == 'B: "plain"'


# ---------------------------------------------------------------------------------------
# Task 2: scripts/provision_cloud_run_db_role.py
# ---------------------------------------------------------------------------------------


def test_role_dsn_substitutes_credentials() -> None:
    pooled = (
        "postgresql://owner:ownerpw@ep-x-pooler.us-west-2.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )
    result = pdb.role_dsn(pooled, "idx_data_ro", "PW123")
    assert result == (
        "postgresql://idx_data_ro:PW123@ep-x-pooler.us-west-2.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )


def test_role_dsn_rejects_unpooled_host() -> None:
    unpooled = "postgresql://owner:ownerpw@ep-x.us-west-2.aws.neon.tech/neondb?sslmode=require"
    with pytest.raises(ValueError, match="pooler"):
        pdb.role_dsn(unpooled, "idx_data_ro", "PW123")


def test_role_statement_create() -> None:
    stmt = pdb.role_statement(exists=False, role="idx_data_ro", password="PW")
    rendered = stmt.as_string(None)
    assert rendered == 'CREATE ROLE "idx_data_ro" WITH LOGIN PASSWORD \'PW\''


def test_role_statement_alter() -> None:
    stmt = pdb.role_statement(exists=True, role="idx_data_ro", password="PW")
    rendered = stmt.as_string(None)
    assert rendered == 'ALTER ROLE "idx_data_ro" WITH LOGIN PASSWORD \'PW\''


def test_provisioning_statements_order_and_content() -> None:
    statements = pdb.provisioning_statements(
        role="idx_data_ro",
        database="neondb",
        kv_tables=pdb.KV_TABLES,
        password="PW",
    )
    rendered = [
        s.as_string(None) if hasattr(s, "as_string") else s for s in statements
    ]

    assert 'GRANT CONNECT ON DATABASE "neondb" TO "idx_data_ro"' in rendered
    assert 'GRANT USAGE ON SCHEMA public TO "idx_data_ro"' in rendered

    assert pdb.KV_TABLES == ("mcp_oauth_kv", "mcp_oauth_kv_journal", "mcp_oauth_kv_journal_ro")
    assert any(
        r == 'GRANT SELECT, INSERT, UPDATE, DELETE ON "mcp_oauth_kv_journal" TO "idx_data_ro"'
        for r in rendered
    )
    for kv in pdb.KV_TABLES:
        create_idx = [
            r
            for r in rendered
            if r.startswith(f'CREATE TABLE IF NOT EXISTS "{kv}"')
        ]
        assert create_idx, f"missing CREATE TABLE for {kv}"
        create_sql = create_idx[0]
        for col in (
            "collection",
            "key",
            "value",
            "ttl",
            "created_at",
            "expires_at",
        ):
            assert col in create_sql
        assert "PRIMARY KEY" in create_sql

        index_stmts = [
            r for r in rendered if r.startswith(f'CREATE INDEX IF NOT EXISTS "idx_{kv}_expires_at"')
        ]
        assert index_stmts, f"missing CREATE INDEX for {kv}"
        assert "expires_at" in index_stmts[0]
        assert "IS NOT NULL" in index_stmts[0]

        grant_dml = [
            r
            for r in rendered
            if r
            == (
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{kv}" TO "idx_data_ro"'
            )
        ]
        assert grant_dml, f"missing DML grant for {kv}"

    assert (
        'GRANT SELECT ON ALL TABLES IN SCHEMA public TO "idx_data_ro"' in rendered
    )
    assert (
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO "
        '"idx_data_ro"' in rendered
    )

    # Order: GRANT CONNECT, then USAGE, then per-table CREATE TABLE/INDEX, then the two
    # broad SELECT grants, then per-table DML grants.
    connect_i = rendered.index('GRANT CONNECT ON DATABASE "neondb" TO "idx_data_ro"')
    usage_i = rendered.index('GRANT USAGE ON SCHEMA public TO "idx_data_ro"')
    select_all_i = rendered.index(
        'GRANT SELECT ON ALL TABLES IN SCHEMA public TO "idx_data_ro"'
    )
    default_priv_i = rendered.index(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO "
        '"idx_data_ro"'
    )
    assert connect_i < usage_i < select_all_i < default_priv_i

    dml_indices = [
        i
        for i, r in enumerate(rendered)
        if r.startswith("GRANT SELECT, INSERT, UPDATE, DELETE")
    ]
    assert all(i > default_priv_i for i in dml_indices)


def test_secret_write_argv_create() -> None:
    argv = pdb.secret_write_argv("vinn-idx-data-postgres-dsn", "vinn", exists=False)
    assert argv == [
        "gcloud",
        "secrets",
        "create",
        "vinn-idx-data-postgres-dsn",
        "--project=vinn",
        "--replication-policy=automatic",
        "--data-file=-",
    ]


def test_secret_write_argv_add_version() -> None:
    argv = pdb.secret_write_argv("vinn-idx-data-postgres-dsn", "vinn", exists=True)
    assert argv == [
        "gcloud",
        "secrets",
        "versions",
        "add",
        "vinn-idx-data-postgres-dsn",
        "--project=vinn",
        "--data-file=-",
    ]


class _FakeCursor:
    def __init__(self, executed: list[str], role_exists: bool = False) -> None:
        self.executed = executed
        self._role_exists = role_exists
        self._last_query: str | None = None

    def execute(self, query: Any, params: Any = None) -> None:  # noqa: ARG002
        rendered = query.as_string(None) if hasattr(query, "as_string") else query
        self.executed.append(rendered)
        self._last_query = rendered

    def fetchone(self) -> tuple[Any, ...] | None:
        if self._last_query and "pg_roles" in self._last_query:
            return (1,) if self._role_exists else None
        if self._last_query and "current_database" in self._last_query:
            return ("neondb",)
        return None

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *exc: Any) -> None:
        return None


class _FakeConn:
    def __init__(self, role_exists: bool = False) -> None:
        self.executed: list[str] = []
        self._role_exists = role_exists

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.executed, role_exists=self._role_exists)

    def execute(self, query: Any, params: Any = None) -> _FakeCursor:  # noqa: ARG002
        cur = _FakeCursor(self.executed, role_exists=self._role_exists)
        cur.execute(query, params)
        return cur

    def close(self) -> None:
        return None


def test_provision_main_never_leaks_password_and_writes_dsn_via_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sentinel_password = "SENTINELPASSWORDxyz"
    fake_conn = _FakeConn(role_exists=False)

    monkeypatch.setattr(pdb, "psycopg", pdb.psycopg)  # keep module reference intact
    monkeypatch.setattr(pdb.psycopg, "connect", lambda *a, **k: fake_conn)  # type: ignore[attr-defined]
    monkeypatch.setattr(pdb.secrets, "token_urlsafe", lambda n: sentinel_password)  # noqa: ARG005

    captured_inputs: list[str] = []
    captured_argvs: list[list[str]] = []

    class _FakeCompleted:
        returncode = 1  # secret does not exist yet -> "create" path

    def fake_run(argv: list[str], **kwargs: Any) -> _FakeCompleted:
        captured_argvs.append(argv)
        if "input" in kwargs:
            captured_inputs.append(kwargs["input"])
        return _FakeCompleted()

    monkeypatch.setattr(pdb.subprocess, "run", fake_run)

    fake_settings = type(
        "FakeSettings",
        (),
        {
            "neon_dsn_unpooled": type(
                "S", (), {"get_secret_value": lambda self: "postgresql://owner:pw@ep-x.neon.tech/neondb"}
            )(),
            "neon_dsn_pooled": type(
                "S",
                (),
                {
                    "get_secret_value": lambda self: (
                        "postgresql://owner:pw@ep-x-pooler.us-west-2.aws.neon.tech/neondb"
                        "?sslmode=require"
                    )
                },
            )(),
        },
    )()
    monkeypatch.setattr(pdb, "load_settings", lambda: fake_settings)

    exit_code = pdb.main(
        [
            "provision_cloud_run_db_role.py",
            "--project",
            "vinn",
        ]
    )
    assert exit_code == 0

    captured = capsys.readouterr()
    assert sentinel_password not in captured.out
    assert sentinel_password not in captured.err

    for argv in captured_argvs:
        for element in argv:
            assert sentinel_password not in element

    assert any(sentinel_password in inp for inp in captured_inputs)


def test_drop_spike_table_executes_only_that_statement(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_conn = _FakeConn()
    monkeypatch.setattr(pdb.psycopg, "connect", lambda *a, **k: fake_conn)  # type: ignore[attr-defined]

    fake_settings = type(
        "FakeSettings",
        (),
        {
            "neon_dsn_unpooled": type(
                "S", (), {"get_secret_value": lambda self: "postgresql://owner:pw@ep-x.neon.tech/neondb"}
            )(),
            "neon_dsn_pooled": type(
                "S",
                (),
                {
                    "get_secret_value": lambda self: (
                        "postgresql://owner:pw@ep-x-pooler.us-west-2.aws.neon.tech/neondb"
                    )
                },
            )(),
        },
    )()
    monkeypatch.setattr(pdb, "load_settings", lambda: fake_settings)

    exit_code = pdb.main(["provision_cloud_run_db_role.py", "--drop-spike-table"])
    assert exit_code == 0
    assert fake_conn.executed == ['DROP TABLE IF EXISTS "mcp_oauth_kv_spike"']


class _RaisingCursor:
    """Fake cursor for check_read_only: SELECT succeeds, INSERT/CREATE TABLE raise
    InsufficientPrivilege."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)
        q = query.strip().upper()
        if q.startswith("SELECT"):
            return
        raise pdb.psycopg.errors.InsufficientPrivilege(query)

    def __enter__(self) -> "_RaisingCursor":
        return self

    def __exit__(self, *exc: Any) -> None:
        return None


class _RaisingConn:
    def cursor(self) -> _RaisingCursor:
        return _RaisingCursor()


class _AllowingCursor:
    """Every probe succeeds -- used to prove check_read_only reports failures."""

    def execute(self, query: str) -> None:  # noqa: ARG002
        return None

    def __enter__(self) -> "_AllowingCursor":
        return self

    def __exit__(self, *exc: Any) -> None:
        return None


class _AllowingConn:
    def cursor(self) -> _AllowingCursor:
        return _AllowingCursor()


def test_check_read_only_passes_when_writes_refused() -> None:
    failures = pdb.check_read_only(_RaisingConn())
    assert failures == []


def test_check_read_only_reports_unexpected_success() -> None:
    failures = pdb.check_read_only(_AllowingConn())
    assert len(failures) > 0
