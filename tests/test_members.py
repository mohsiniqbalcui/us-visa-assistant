"""Accounts for applicants: sign-in, separate data, deleting, and the screens.

With TEST_DATABASE_URL set, the same tests run on a real PostgreSQL database. Without it they use SQLite.
"""
import os
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Base, Member, MemberAssessment, MemberChecklist, MemberProfile, now
from app.database.repository import Repository, is_postgres, make_engine
from app.services import member_service
from app.services.account_service import CLOSED_SECONDS, MAX_TRIES
from app.services.member_service import MemberError, Members, bring_along
from app.ui import common
from tests.conftest import STRONG, WEAK
from tests.test_screens import open_screen, private_setup  # noqa: F401  the fixture runs by itself

PASSWORD = "a long password"
STATE = {"readiness": "develop", "result": {"areas": {a: {"level": "weak", "score": 1} for a in ("eb2", "p1", "p2", "p3")}}}


class Clock:
    """A clock that the test moves by hand."""
    time = 0.0

    def __call__(self):
        return self.time


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'm.db'}")
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


def rows(engine):
    with Session(engine) as db:
        return [len(list(db.scalars(select(t)))) for t in (Member, MemberProfile, MemberChecklist, MemberAssessment)]


def test_two_accounts_never_see_each_other(engine):
    members = Members(engine)
    ana, ben = members.data(members.join("Ana", PASSWORD, PASSWORD)), members.data(members.join("ben", PASSWORD, PASSWORD))
    for person, degree in ((ana, "masters"), (ben, "none")):
        person.save_profile({"answers": {"degree": degree}, "occupation": degree, "endeavor": "y"})
        person.save_checklist("h1b", {"offer": degree})
        person.save_assessment(0, STATE)
    ana.save_checklist("h1b", {"offer": "doc"})
    assert ana.load_profile()["answers"] == {"degree": "masters"} and ben.load_profile()["occupation"] == "none"
    assert ana.load_checklist("h1b") == {"offer": "doc"} and ben.load_checklist("h1b") == {"offer": "none"}
    assert len(ana.history()) == len(ben.history()) == 1 and ana.history()[0]["levels"]["p1"] == "weak"
    # Deleting one account leaves nothing of it and does not touch the other one.
    ana.delete_everything()
    assert rows(engine) == [1, 1, 1, 1] and ben.load_checklist("h1b") == {"offer": "none"}
    assert not members.exists(ana.member_id)
    with pytest.raises(MemberError, match="wrong"):
        members.enter("ana", PASSWORD)


def test_the_password_is_never_stored(engine):
    Members(engine).join("ana", PASSWORD, PASSWORD)
    with Session(engine) as db:
        member = db.scalars(select(Member)).one()
        assert PASSWORD not in member.secret and len(member.secret) > 100


@pytest.mark.parametrize("name,password,again,reason", [
    ("a", PASSWORD, PASSWORD, "bad_name"), ("ana@mail.com", PASSWORD, PASSWORD, "bad_name"), ("ana", "short", "short", "short_password"),
    ("ana", PASSWORD, "another password", "different"), ("BEN", PASSWORD, PASSWORD, "name_taken")])
def test_wrong_input_is_explained(engine, name, password, again, reason):
    from app.resources import text
    members = Members(engine)
    members.join("ben", PASSWORD, PASSWORD)
    with pytest.raises(MemberError, match=reason):
        members.join(name, password, again)
    assert text(f"history.errors.{reason}")


def test_guessing_closes_the_account_for_a_while(engine):
    clock = Clock()
    members = Members(engine, clock)
    number = members.join("ana", PASSWORD, PASSWORD)
    for _ in range(MAX_TRIES):
        with pytest.raises(MemberError):
            members.enter("ana", "a wrong password")
    with pytest.raises(MemberError):
        members.enter("ana", PASSWORD)
    clock.time = CLOSED_SECONDS
    assert members.enter(" Ana ", PASSWORD) == number


def test_too_many_new_accounts_are_stopped(engine, monkeypatch):
    monkeypatch.setattr(member_service, "NEW_PER_HOUR", 1)
    clock = Clock()
    members = Members(engine, clock)
    members.join("ana", PASSWORD, PASSWORD)
    with pytest.raises(MemberError, match="too_many"):
        members.join("ben", PASSWORD, PASSWORD)
    clock.time = 3601
    assert members.join("ben", PASSWORD, PASSWORD)


def test_unused_accounts_are_deleted_after_a_year(engine):
    members = Members(engine)
    old, new = members.join("old", PASSWORD, PASSWORD), members.join("new", PASSWORD, PASSWORD)
    members.data(old).save_assessment(0, STATE)
    with Session(engine) as db:
        db.get(Member, old).seen_at = now() - timedelta(days=366)
        db.commit()
    assert members.forget_unused() == 1
    assert not members.exists(old) and members.exists(new) and rows(engine)[3] == 0


def test_a_new_account_takes_the_visit_along(engine):
    visit, members = Repository(), Members(engine)
    visit.save_profile({"answers": {"degree": "masters"}, "occupation": "x", "endeavor": "y"})
    visit.save_checklist("h1b", {"offer": "doc"})
    visit.save_assessment(1, STATE)
    visit.save_assessment(1, {**STATE, "readiness": "ready"})
    saved = members.data(members.join("ana", PASSWORD, PASSWORD))
    bring_along(visit, saved, ["h1b", "l1a"])
    assert saved.load_profile()["occupation"] == "x" and saved.load_checklist("h1b") == {"offer": "doc"}
    # The order stays, newest first.
    assert [h["readiness"] for h in saved.history()] == ["ready", "develop"]


def test_the_usual_addresses_of_a_database_are_known():
    assert is_postgres("postgres://u:p@h/d") and is_postgres("postgresql://u:p@h/d") and is_postgres("postgresql+psycopg://u:p@h/d")
    assert not is_postgres("sqlite:///a.db")


def press(page, label):
    next(b for b in page.button if b.label == label and b.form_id).click().run()
    assert not page.exception, page.exception


def test_the_screen_makes_an_account_keeps_the_history_and_deletes_it(engine, monkeypatch):
    # The page only asks whether the address is PostgreSQL. The test hands it its own database.
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), save_data=False, database_url="postgresql://x/y"): s)
    accounts = Members(engine)
    monkeypatch.setattr(common, "members", lambda: accounts)
    page = open_screen("history", WEAK)
    page.text_input(key="join_name").set_value("ana")
    page.text_input(key="join_password").set_value(PASSWORD)
    page.text_input(key="join_again").set_value(PASSWORD)
    press(page, "Make an account")
    # Without the agreement nothing is saved.
    assert page.error and rows(engine)[0] == 0
    page.checkbox(key="join_agree").check()
    press(page, "Make an account")
    assert page.session_state["member"]["name"] == "ana" and rows(engine)[0] == 1
    assert not page.text_input  # the forms are gone

    # A result that is saved now is there at the next visit, after a sign-in.
    page.session_state["repository"].save_profile({"answers": STRONG, "occupation": "x", "endeavor": ""})
    page.session_state["repository"].save_assessment(0, STATE)
    page.session_state["repository"].save_assessment(0, STATE)
    later = open_screen("history")
    assert not later.table
    later.text_input(key="member_name").set_value("ana")
    later.text_input(key="member_password").set_value(PASSWORD)
    press(later, "Sign in")
    assert later.table and later.session_state["profile"]["answers"]["degree"] == STRONG["degree"]

    # A long time without a click signs out and leaves nothing on the screen.
    later.session_state["member_seen"] = -1e9
    later.run()
    assert not later.exception and "member" not in later.session_state and not later.table

    # An account that was deleted in another window closes here too.
    other = open_screen("history")
    other.text_input(key="member_name").set_value("ana")
    other.text_input(key="member_password").set_value(PASSWORD)
    press(other, "Sign in")

    # The delete button needs a tick first and then removes the account.
    page.run()
    page.checkbox[-1].check().run()
    page.button[-1].click().run()
    assert rows(engine) == [0, 0, 0, 0] and "member" not in page.session_state
    other.run()
    assert not other.exception and "member" not in other.session_state


def test_without_a_database_the_page_says_so(monkeypatch):
    from app.resources import text
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), save_data=False): s)
    page = open_screen("history")
    assert text("history.only_visit") in [c.value for c in page.caption] and not page.text_input


def test_a_database_that_does_not_answer_is_no_crash(monkeypatch):
    from app.resources import text
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), save_data=False, database_url="postgresql://u:secret@127.0.0.1:1/d"): s)
    page = open_screen("history")
    assert text("history.database_down") in [e.value for e in page.error]
