"""``wait_for_db``: the dev backend waits for Postgres after a restart."""

from __future__ import annotations

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.db.utils import OperationalError

COMMAND = "apps.core.management.commands.wait_for_db"


@pytest.mark.django_db
def test_returns_once_the_database_answers():
    out = StringIO()
    call_command("wait_for_db", stdout=out)
    assert "Database ready." in out.getvalue()


def test_retries_until_the_database_comes_up():
    out = StringIO()
    failures = [OperationalError("starting"), OperationalError("starting"), None]
    with (
        mock.patch(f"{COMMAND}.connection.ensure_connection", side_effect=failures) as ensure,
        mock.patch(f"{COMMAND}.time.sleep") as sleep,
    ):
        call_command("wait_for_db", stdout=out)
    assert ensure.call_count == 3
    assert sleep.call_count == 2
    assert "Database ready." in out.getvalue()


def test_gives_up_after_the_timeout():
    err = StringIO()
    with (
        mock.patch(f"{COMMAND}.connection.ensure_connection", side_effect=OperationalError("down")),
        mock.patch(f"{COMMAND}.time.sleep"),
        pytest.raises(SystemExit) as exited,
    ):
        call_command("wait_for_db", "--timeout", "0", stderr=err)
    assert exited.value.code == 1
    assert "giving up" in err.getvalue()
