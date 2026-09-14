"""engine/tests/test_settings.py -- OPS-08.

Fail-fast and permission tests for engine/config.py's Settings loader. Every bullet in
02-04-PLAN.md's <behavior> block gets its own test. get_settings.cache_clear() runs in a
fixture so tests never leak a cached instance to each other (see 02-04-PLAN.md task 1 note).
"""
from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.config import Settings, assert_env_file_permissions, get_settings, load_settings

POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="POSIX file modes only")


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _write_env(path: Path, content: str, mode: int = 0o600) -> Path:
    path.write_text(content, encoding="utf-8", newline="\n")
    if os.name == "posix":
        os.chmod(path, mode)
    return path


def test_loads_required_and_default_fields(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n")
    settings = load_settings(env_file=env_file)
    assert settings.egress_label == "operator-macbook"
    assert settings.base_url == "https://www.idx.co.id"


def test_missing_env_var_fails_fast(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_BASE_URL=https://www.idx.co.id\n")
    with pytest.raises(ValidationError) as exc_info:
        load_settings(env_file=env_file)
    assert "egress_label" in str(exc_info.value)


def test_unknown_key_rejected(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        "IDX_EGRESS_LABEL=operator-macbook\nIDX_UNKNOWN_KEY=1\n",
    )
    with pytest.raises(ValidationError):
        load_settings(env_file=env_file)


@POSIX_ONLY
def test_group_readable_env_file_refused(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n", mode=0o644
    )
    with pytest.raises(PermissionError) as exc_info:
        load_settings(env_file=env_file)
    assert "chmod 600" in str(exc_info.value)


@POSIX_ONLY
def test_mode_0600_env_file_accepted(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n", mode=0o600
    )
    settings = load_settings(env_file=env_file)
    assert settings.egress_label == "operator-macbook"


def test_nonexistent_env_file_fails_on_missing_field(tmp_path: Path) -> None:
    env_file = tmp_path / "does-not-exist.env"
    with pytest.raises(ValidationError) as exc_info:
        load_settings(env_file=env_file)
    assert "egress_label" in str(exc_info.value)


def test_settings_is_frozen(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n")
    settings = load_settings(env_file=env_file)
    with pytest.raises(ValidationError):
        settings.egress_label = "changed"


def test_secret_str_masked_in_repr_and_str(tmp_path: Path) -> None:
    fake_token = "not-a-real-token-fixture-value-0123456789"
    env_file = _write_env(
        tmp_path / ".env",
        f"IDX_EGRESS_LABEL=operator-macbook\nIDX_GITHUB_TOKEN={fake_token}\n",
    )
    settings = load_settings(env_file=env_file)
    assert fake_token not in repr(settings)
    assert fake_token not in str(settings)
    assert settings.github_token is not None
    assert "**********" in repr(settings.github_token) or "**********" in str(
        settings.github_token
    )


def test_get_settings_returns_cached_singleton(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("engine.config.DEFAULT_ENV_FILE", env_file)
    first = get_settings()
    second = get_settings()
    assert first is second


def test_get_settings_cache_clear_available() -> None:
    assert hasattr(get_settings, "cache_clear")


def test_assert_env_file_permissions_noop_when_missing(tmp_path: Path) -> None:
    missing = tmp_path / "missing.env"
    assert_env_file_permissions(missing)  # must not raise


def test_settings_class_is_importable() -> None:
    assert issubclass(Settings, object)


def test_postgres_and_raw_data_settings_default_safely() -> None:
    # _env_file=None: Settings.model_config reads ".env" relative to CWD by default (engine/
    # config.py), so a real repo-root .env with IDX_POSTGRES_DSN set (needed for local Docker
    # Compose Postgres, 07-OPS-RECORD.md) would otherwise leak into this "bare defaults" test.
    settings = Settings(_env_file=None, egress_label="t")  # type: ignore[call-arg]
    assert settings.postgres_dsn is None
    assert settings.postgres_test_dsn is None
    assert settings.raw_data_dir == Path("var/raw")


def test_journal_lock_and_cas_settings_default(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n")
    settings = load_settings(env_file=env_file)
    assert settings.journal_lock_timeout_seconds == 5.0
    assert settings.journal_cas_max_attempts == 3


def test_journal_cas_max_attempts_override(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        "IDX_EGRESS_LABEL=operator-macbook\nIDX_JOURNAL_CAS_MAX_ATTEMPTS=7\n",
    )
    settings = load_settings(env_file=env_file)
    assert settings.journal_cas_max_attempts == 7


_NEON_DSN = "postgresql://neon_user:s3cr3t-pw@ep-test-123.us-west-2.aws.neon.tech/idx?sslmode=require"


def test_neon_dsns_load_from_env(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        f"IDX_EGRESS_LABEL=operator-macbook\nIDX_NEON_DSN_UNPOOLED={_NEON_DSN}\n",
    )
    settings = load_settings(env_file=env_file)
    assert settings.neon_dsn_unpooled is not None
    assert settings.neon_dsn_unpooled.get_secret_value() == _NEON_DSN


def test_neon_dsns_default_to_none(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path / ".env", "IDX_EGRESS_LABEL=operator-macbook\n")
    settings = load_settings(env_file=env_file)
    assert settings.neon_dsn_unpooled is None
    assert settings.neon_dsn_pooled is None


def test_neon_dsn_is_masked_in_repr(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        f"IDX_EGRESS_LABEL=operator-macbook\nIDX_NEON_DSN_POOLED={_NEON_DSN}\n",
    )
    settings = load_settings(env_file=env_file)
    assert "s3cr3t-pw" not in repr(settings.neon_dsn_pooled)
    assert "s3cr3t-pw" not in str(settings)


def test_misspelled_neon_key_rejected(tmp_path: Path) -> None:
    env_file = _write_env(
        tmp_path / ".env",
        f"IDX_EGRESS_LABEL=operator-macbook\nIDX_NEON_DSN_POOL={_NEON_DSN}\n",
    )
    with pytest.raises(ValidationError):
        load_settings(env_file=env_file)
