"""S54 invited policy and operator CLI: synthetic configuration only."""

from typing import Any, cast
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app import cli
from app.core.settings import Settings
from tests.unit.test_s37_production_config import production


@pytest.mark.parametrize(
    "values",
    [
        {"workspace_access_policy": "invited", "data_source": "mock"},
        {"workspace_access_policy": "invalid"},
    ],
)
def test_s54_t01_invalid_policy_configuration(values):
    with pytest.raises(ValidationError):
        Settings(**{"_env_file": None, **values})


def test_s54_t01_production_requires_invited():
    with pytest.raises(ValidationError, match="workspace_access_policy"):
        production(workspace_access_policy="open")
    assert production(workspace_access_policy="invited").workspace_access_policy == "invited"


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--user-id", "bad", "--action", "grant"],
        ["--user-id", str(uuid4()), "--action", "unknown"],
    ],
)
def test_s54_t10_invalid_cli_before_database(args, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["workspace-access", *args])
    assert error.value.code == 2 and capsys.readouterr().out == ""


def test_s54_t10_cli_errors_sanitized(monkeypatch, capsys):
    import psycopg

    async def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE_DSN_SQL_KEY")

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail)
    assert cli.main(["workspace-access", "--user-id", str(uuid4()), "--action", "grant"]) == 1
    result = capsys.readouterr()
    assert result.out == "" and "PRIVATE_DSN_SQL_KEY" not in result.err


@pytest.mark.parametrize("mode", ["stored", "enforced"])
def test_s54_t10_cli_success_fixed_open_explicit(monkeypatch, capsys, mode):
    import psycopg

    from app.db import workspace_access

    class Connection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    async def connect(*args, **kwargs):
        assert kwargs["autocommit"] and kwargs["options"] == "-c statement_timeout=5000"
        return Connection()

    async def change(conn, uid, action):
        assert action == "grant"
        return mode

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    monkeypatch.setattr(workspace_access, "set_access", change)
    assert cli.main(["workspace-access", "--user-id", str(uuid4()), "--action", "grant"]) == 0
    result = capsys.readouterr()
    assert result.err == ""
    assert result.out == (
        "Workspace grant stored; not enforced in this environment.\n"
        if mode == "stored"
        else "Workspace access updated.\n"
    )


async def test_s54_t08_ambiguous_lock_acquisition_closes_session():
    import asyncio

    from app.db.workspace_access import _lock

    class Canceled:
        closed = False

        async def execute(self, *args):
            raise asyncio.CancelledError()

        async def close(self):
            self.closed = True

    conn = Canceled()
    with pytest.raises(asyncio.CancelledError):
        async with _lock(cast(Any, conn), uuid4(), shared=True):
            pytest.fail("entered")
    assert conn.closed


async def test_s54_t08_unlock_failure_preserves_original_error():
    from app.db.workspace_access import _lock

    class BrokenRelease:
        closed = False
        calls = 0

        async def execute(self, *args):
            self.calls += 1
            if self.calls > 1:
                raise RuntimeError("release failed")
            return self

        async def fetchone(self):
            return {"locked": True}

        async def close(self):
            self.closed = True

    conn = BrokenRelease()
    with pytest.raises(ValueError, match="original"):
        async with _lock(cast(Any, conn), uuid4(), shared=True):
            raise ValueError("original")
    assert conn.closed


async def test_s54_t08_account_acquisition_close_failure_preserves_cancellation():
    import asyncio

    from app.db.deletion import _account_work

    class Failed:
        async def execute(self, *args):
            raise asyncio.CancelledError()

        async def close(self):
            raise RuntimeError("close failed")

    with pytest.raises(asyncio.CancelledError):
        async with _account_work(cast(Any, Failed()), uuid4()):
            pytest.fail("entered")


async def test_s54_t08_account_release_close_failure_preserves_original():
    from app.db.deletion import _account_work

    class Failed:
        closed = False
        calls = 0

        async def execute(self, *args):
            self.calls += 1
            if self.calls == 3:
                raise RuntimeError("unlock failed")
            return self

        async def fetchone(self):
            return {"locked": True, "generation": 0, "state": "complete"}

        async def close(self):
            raise RuntimeError("close failed")

    with pytest.raises(ValueError, match="original"):
        async with _account_work(cast(Any, Failed()), uuid4()):
            raise ValueError("original")


async def test_s54_t08_admission_lock_database_failure_is_safe503():
    import psycopg

    from app.core.errors import AppError
    from app.db.workspace_access import _lock

    class Failed:
        closed = False

        async def execute(self, *args):
            raise psycopg.OperationalError("PRIVATE_LOCK_FAILURE")

        async def close(self):
            self.closed = True

    conn = Failed()
    with pytest.raises(AppError) as error:
        async with _lock(cast(Any, conn), uuid4(), shared=True):
            pytest.fail("entered")
    assert error.value.status == 503 and "PRIVATE" not in error.value.message and conn.closed
