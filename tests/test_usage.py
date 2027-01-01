"""Usage numbers: they add up, and they hold nothing about a person. TEST_DATABASE_URL runs them on PostgreSQL."""
import os
from dataclasses import replace
from datetime import timedelta
from threading import Thread

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.database.models import Base, UsageCount, now
from app.database.repository import make_engine
from app.resources import text
from app.services.usage_service import LEAST, Usage, names
from app.ui import common
from tests.conftest import RESUME, WEAK
from tests.test_screens import open_screen, press, private_setup  # noqa: F401  the fixture runs by itself


@pytest.fixture
def usage(tmp_path):
    engine = make_engine(os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'u.db'}")
    yield Usage(engine)
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_numbers_add_up_and_only_known_names_count(usage):
    today = now().date()
    usage.add("visa", ["h1b", "l1a", "Lena Hartwig"])
    usage.add("visa", ["h1b"])
    usage.add("visa", ["h1b"], today - timedelta(days=100))
    assert usage.totals("visa", 30) == {"h1b": 2, "l1a": 1} and usage.totals("visa", 365)["h1b"] == 3
    assert usage.since() == today - timedelta(days=100)
    with pytest.raises(ValueError):
        usage.add("name", ["x"])


def test_the_table_has_no_place_for_a_person(usage):
    assert {c["name"] for c in inspect(usage.engine).get_columns("usage_counts")} == {"day", "event", "item", "count"}


def test_visitors_at_the_same_moment_all_count(usage):
    visitors = [Thread(target=usage.add, args=("visa", ["h1b", "l1a", "eb1a"])) for _ in range(12)]
    for visitor in visitors:
        visitor.start()
    for visitor in visitors:
        visitor.join()
    assert usage.totals("visa", 1) == {"h1b": 12, "l1a": 12, "eb1a": 12}


def test_every_event_has_words():
    for event in ("visa", "gap", "missing", "result"):
        assert names(event) and text(f"usage.{event}")


def test_the_screens_count_once_per_visit_and_hide_small_numbers(usage, monkeypatch):
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), usage_numbers=True): s)
    monkeypatch.setattr(common, "_usage", lambda: usage)
    files = [{"name": "cv.pdf", "kind": "resume", "text": RESUME, "passages": 2, "claims": [], "quotes": [], "degree": None}]
    page = open_screen("assessment", WEAK, files)
    press(page, "assessment.run")
    press(page, "assessment.again")
    assert not page.exception and usage.totals("visa", 1) == {"eb2_niw": 1} and usage.totals("gap", 1)
    # A made-up candidate does not count, and an own file does.
    for made_up, counted in ((True, False), (False, True)):
        check = open_screen("evidence", documents=[{**files[0], "made_up": made_up}])
        check.button(key="run_check").click().run()
        assert not check.exception and bool(usage.totals("missing", 1)) == counted
    shown = open_screen("usage")
    assert text("usage.few", least=LEAST) in [c.value for c in shown.caption]
    # Everything in the table is a name from our own files.
    with Session(usage.engine) as db:
        assert all(row.item in names(row.event) for row in db.scalars(select(UsageCount)))


def test_a_broken_database_never_stops_the_work(usage):
    Base.metadata.drop_all(usage.engine)
    usage.add("visa", ["h1b"])


def test_switched_off_means_nothing_is_counted(monkeypatch):
    assert common.settings().usage_numbers is False and common.usage() is None
    page = open_screen("usage")
    assert text("usage.off") in [i.value for i in page.info]
