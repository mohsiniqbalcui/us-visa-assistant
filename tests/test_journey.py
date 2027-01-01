"""Tests for the guided steps: the check marks, skipping, and where each button leads."""
from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.database.repository import make_engine
from app.domain import journey, rules
from app.resources import text
from app.services.member_service import Members
from app.ui import common
from tests.test_paths import CV
from tests.test_screens import WEAK, open_screen, private_setup  # noqa: F401  the fixture runs by itself

ROOT = Path(__file__).parents[1]


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    """An app that offers accounts, with a small database in a file instead of PostgreSQL."""
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), save_data=False, database_url="postgresql://x/y"): s)
    found = Members(make_engine(f"sqlite:///{tmp_path / 'm.db'}"))
    monkeypatch.setattr(common, "members", lambda: found)
    return found


def whole_app():
    """The real app with its menu, so a button can really change the page."""
    page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30).run()
    assert not page.exception, page.exception
    return page


def click(page, key):
    page.button(key=key).click().run()
    assert not page.exception, page.exception


def join(page):
    for key, value in (("join_name", "ana"), ("join_password", "a long password"), ("join_again", "a long password")):
        page.text_input(key=key).set_value(value)
    page.checkbox(key="join_agree").check()
    next(b for b in page.button if b.label == text("history.join")).click().run()
    assert not page.exception, page.exception


# ---------- The rules of the check marks ----------

def test_a_new_visitor_has_one_next_step():
    result = journey.states(set(), set())
    assert result["account"] == "next" and list(result.values()).count("next") == 1
    assert set(result.values()) == {"next", "open"}


def test_a_skipped_step_gets_no_check_mark():
    result = journey.states(set(), {"account"})
    assert result["account"] == "skipped" and journey.next_step(result) == "resume"


def test_only_optional_steps_can_be_passed():
    # A later finished step passes the optional ones, but the required ones stay open.
    result = journey.states({"result"}, set())
    assert result["account"] == result["resume"] == result["proof"] == "skipped"
    assert result["visa"] == "next" and result["questions"] == "open"
    assert journey.states(set(), {"visa"})["visa"] == "open"


def test_nothing_is_next_when_everything_is_done():
    assert journey.next_step(journey.states(set(journey.STEPS), set())) is None


def test_neighbours_stop_at_both_ends():
    assert journey.neighbour("account", journey.STEPS, -1) is None
    assert journey.neighbour("plan", journey.STEPS, 1) is None
    assert journey.neighbour("visa", journey.STEPS, 1) == "questions"


def test_every_step_has_its_words():
    for step in journey.STEPS:
        assert text(f"steps_bar.names.{step}") and text(f"steps_bar.about.{step}")


# ---------- The screens ----------

def test_a_new_account_lands_on_the_next_step_with_a_welcome(accounts):
    page = whole_app()
    click(page, "hero_start")
    click(page, "step_next_away_account")
    join(page)
    assert page.title[0].value == text("start.resume_title")
    assert any("ana" in s.value for s in page.success)
    assert any(b.key == "step_done_away_account" for b in page.button)


def test_a_returning_account_goes_on_where_it_stopped(accounts):
    number = accounts.join("ana", "a long password", "a long password")
    accounts.data(number).save_situation({"status": "h1b", "reached": ["resume"]})
    page = open_screen("start")
    page.text_input(key="member_name").set_value("ana")
    page.text_input(key="member_password").set_value("a long password")
    next(b for b in page.button if b.label == text("history.sign_in")).click().run()
    assert not page.exception and page.session_state["welcome"]["kind"] == "back"
    assert page.session_state["situation"]["reached"] == ["resume"]


def test_without_accounts_the_step_is_left_out():
    page = open_screen("start")
    assert not any(b.key.endswith("_account") for b in page.button)
    assert page.title[0].value == text("start.resume_title")


def test_skipping_the_resume_opens_the_next_step():
    page = open_screen("start")
    click(page, "foot_skip")
    assert common.repository().load_situation()["skipped"] == ["resume"]
    assert page.session_state["start_step"] == "visa"


def test_a_resume_gets_its_check_mark():
    page = open_screen("start", documents=CV)
    assert any(b.key == "step_done_away_resume" for b in page.button)


@pytest.mark.parametrize("name", ["assessment", "plan"])
@pytest.mark.parametrize("mode", ["simple", "professional"])
def test_a_page_that_is_too_early_shows_one_clear_way(name, mode):
    page = open_screen(name, mode=mode)
    assert page.button(key="locked_go").proto.type == "primary"
    assert page.subheader[0].value == text(f"{name}.locked")


def test_the_too_early_result_leads_to_the_first_open_topic():
    first = {q: WEAK[q] for q in list(rules.REQUIRED)[:1] if q in WEAK}
    page = open_screen("assessment", answers=first)
    assert any(f"{len(first)} of {len(rules.REQUIRED)}" in m.value for m in page.markdown)


def test_the_questions_come_one_topic_at_a_time():
    page = open_screen("profile")
    topics = common.words()["steps"]
    assert page.subheader[0].value == topics[0]["title"]
    click(page, "topic_on")
    assert page.subheader[0].value == topics[1]["title"]
    # The last topic says what is still open, and one button leads there.
    click(page, f"topic_{len(topics) - 1}")
    assert page.warning
    click(page, "topic_open")
    assert page.subheader[0].value == topics[0]["title"]


def test_answers_survive_a_change_of_topic():
    page = open_screen("profile")
    radio = page.radio[0]
    name = radio.key.removeprefix("w_")
    value = next(q for q in common.words()["questions"] if q["id"] == name)["options"][0]["value"]
    radio.set_value(value).run()
    click(page, "topic_on")
    click(page, "topic_back")
    assert page.radio(key=f"w_{name}").value == value
    assert common.repository().load_profile()["answers"][name] == value


def test_complete_answers_lead_to_the_proof():
    page = open_screen("profile", answers=WEAK)
    assert page.button(key="foot_on").label == text("steps_bar.on", step=text("steps_bar.names.proof"))


def test_the_plan_never_leads_to_another_closed_page():
    # Open questions first. Only complete answers lead to the result.
    assert open_screen("plan").button(key="locked_go").label == text("assessment.to_questions")
    assert open_screen("plan", answers=WEAK).button(key="locked_go").label == text("plan.to_result")
