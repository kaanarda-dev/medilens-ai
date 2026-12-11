"""The device-test database tool: name guard, build, non-empty refusal and cleanup.

Uses a uniquely named ``…_device_test`` database on the test server and always drops it.
"""

import uuid

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.models import Medication, OfficialDocument
from tests.integration.conftest import TEST_DATABASE_URL
from tests.tools import device_test_db


def _url(name: str) -> str:
    assert TEST_DATABASE_URL is not None
    return make_url(TEST_DATABASE_URL).set(database=name).render_as_string(hide_password=False)


def _exists(name: str) -> bool:
    admin = create_engine(_url("postgres"), poolclass=NullPool)
    with admin.connect() as connection:
        found = connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name})
    admin.dispose()
    return bool(found)


@pytest.mark.parametrize("name", ["medilens", "medilens_test", "x_device_test; DROP"])
def test_refuses_databases_not_named_device_test(name: str) -> None:
    with pytest.raises(SystemExit, match="_device_test"):
        device_test_db.main(["--database-url", _url(name)])
    with pytest.raises(SystemExit, match="_device_test"):
        device_test_db.main(["--database-url", _url(name), "--drop"])


def test_build_refuse_rebuild_and_drop(capsys: pytest.CaptureFixture[str]) -> None:
    name = f"medilens_it_{uuid.uuid4().hex[:8]}_device_test"
    url = _url(name)
    try:
        assert device_test_db.main(["--database-url", url]) == 0
        assert "FICTIONAL data only" in capsys.readouterr().out
        engine = create_engine(url, poolclass=NullPool)
        with engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(Medication)) == 3
            assert connection.scalar(select(func.count()).select_from(OfficialDocument)) == 6
        engine.dispose()

        # A populated catalogue is never overwritten without --recreate.
        with pytest.raises(SystemExit, match="not empty"):
            device_test_db.main(["--database-url", url])
        assert device_test_db.main(["--database-url", url, "--recreate"]) == 0

        assert device_test_db.main(["--database-url", url, "--drop"]) == 0
        assert not _exists(name)
        assert device_test_db.main(["--database-url", url, "--drop"]) == 0
        assert "did not exist" in capsys.readouterr().out
    finally:
        if _exists(name):
            device_test_db._drop_database(url)
