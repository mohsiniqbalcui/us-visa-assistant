"""Find my visa: the rules, the wishes in a person's own words, the dates, and the screens."""
from dataclasses import replace
from datetime import date

import pytest

from app.database.repository import Repository, make_engine
from app.domain import paths
from app.resources import load, text
from app.services import path_service
from app.services.case_service import criteria, paths as case_paths
from app.services.checklist_service import all_visas
from app.services.member_service import Members
from app.services.path_report import make_report
from app.ui import common
from tests.conftest import RESUME
from tests.test_screens import open_screen, private_setup  # noqa: F401  the fixture runs by itself

CV = [{"name": "cv.pdf", "kind": "resume", "text": RESUME, "passages": 2, "claims": [], "quotes": [], "degree": None}]


def situation(**values):
    return {**paths.empty(), "status": "h1b", **values}


def bands(documents=CV, **values):
    return {r["visa"]: r["band"] for r in path_service.suggestions(situation(**values), documents)}


def test_the_facts_are_complete_and_official():
    data, goals = load("paths"), set(load("paths")["goals"])
    hosts = load("pipeline")["official_hosts"]
    for status in data["statuses"].values():
        # YAML turns a bare no into False, so every mark is checked.
        assert "now" not in status or (set(status["now"]) == goals and all(v[0] in ("yes", "part", "no") and v[1] for v in status["now"].values()))
        assert status["problems"] and status["sources"]
    assert set(data["visas"]) <= set(all_visas())
    for visa in data["visas"].values():
        assert set(visa["gives"]) == goals and set(visa["gives"].values()) <= {"yes", "part", "no"} and set(visa["needs"]) <= set(data["facts"])
    links = [s for status in data["statuses"].values() for s in status["sources"]] + data["switch_sources"]
    assert all(url.split("/")[2] in hosts for _, url in links)


def test_the_points_match_the_lists_of_the_evidence_check():
    for key, points in (("eb1a", paths.EB1A), ("o1a", paths.O1A)):
        path = case_paths()[key]
        record = next(g for g in path["groups"] if g["need"] == 3)
        assert {c for item in record["items"] for c in path["items"][item["id"]]} == set(points) <= set(criteria())


@pytest.mark.parametrize("wish,goals", [
    ("I do not want to depend on my employer", ["self_file"]),
    ("I want to change jobs without asking and my wife wants to work", ["change_job", "spouse_work"]),
    ("I dream about a green card. I want to start my own company!", ["permanent", "own_business"]),
    ("I do not want to start a company, but I want to stay longer", ["stay_longer"]),
    ("My six-year limit runs out soon", ["stay_longer"]),
    ("I like my job", []), ("", [])])
def test_wishes_are_read_from_the_persons_own_words(wish, goals):
    assert paths.read_wishes(wish, load("paths")["goals"]) == goals


def test_the_groups_follow_the_resume_and_the_facts():
    alone = bands(goals=["permanent", "self_file"])
    assert alone["eb2_niw"] == "first" and alone["eb2_perm"] == "later" and "h1b" not in alone
    # With an employer the other green cards open up, but they do not free a person from the employer.
    helped = bands(goals=["permanent", "self_file"], facts=["sponsor"])
    assert helped["eb2_perm"] == "check" and helped["l1a"] == "later"
    # The visa type that gives every wish comes before the others.
    assert path_service.suggestions(situation(goals=["self_file"]), CV)[0]["visa"] in ("eb2_niw", "eb1a")
    # Without a resume nothing is "first", except a transfer that needs no resume.
    assert "first" not in bands(documents=[], goals=["permanent"]).values()
    poor = [{**CV[0], "text": "Worked as a driver from 2019 to 2020 in a small town."}]
    assert bands(documents=poor)["eb2_niw"] == "later"


def test_the_home_residence_rule_holds_everything_back():
    results = path_service.suggestions(situation(status="j1", facts=["two_year", "sponsor", "transfer"]), CV)
    assert all(r["band"] != "first" for r in results)
    assert text("start.held") in path_service.reasons(results[0])
    temporary = next(r for r in results if not r["green"])
    assert "petition_change" not in paths.route(temporary, True) and "embassy" in paths.route(temporary, True)
    # The tick counts only for J-1.
    assert "first" in bands(facts=["two_year", "sponsor"]).values()


@pytest.mark.parametrize("values,grace,state,days", [
    ({}, True, "unknown", None),
    ({"expiry": "2026-12-31"}, True, "past", -1),
    ({"expiry": "2027-01-01"}, True, "urgent", 0),
    ({"expiry": "2027-06-01"}, True, "soon", 151),
    ({"expiry": "2028-01-01"}, True, "time", 365),
    # 60 days after the job counts only where the rule exists, and never goes past the end of the stay.
    ({"expiry": "2028-01-01", "job_end": "2026-12-31"}, True, "urgent", 59),
    ({"expiry": "2028-01-01", "job_end": "2026-12-31"}, False, "time", 365),
    ({"expiry": "2027-01-11", "job_end": "2026-12-31"}, True, "urgent", 10)])
def test_the_time_left(values, grace, state, days):
    result = paths.clock(situation(**values), grace, date(2027, 1, 1))
    assert (result["state"], result["days"]) == (state, days)


def test_every_option_has_its_words():
    for status, words in load("paths")["statuses"].items():
        for documents in ([], CV, [{**CV[0], "text": "Nothing to see in this file at all."}]):
            now = situation(status=status, goals=list(load("paths")["goals"]), expiry="2030-01-01", job_end="2027-01-01")
            report = make_report(now, path_service.suggestions(now, documents), words, "india", date(2027, 1, 1))
            assert "{" not in report and text("app.disclaimer") in report


def test_the_situation_is_saved_and_deleted():
    repository = Repository()
    assert repository.load_situation() == paths.empty()
    repository.save_situation(situation(wish="x"))
    assert repository.load_situation()["wish"] == "x"
    repository.delete_everything()
    assert repository.load_situation() == paths.empty()


def test_the_page_goes_from_the_situation_to_the_options():
    page = open_screen("start", documents=CV)
    assert not page.expander
    page.button(key="find").click().run()
    assert page.error  # the current visa is missing
    next(p for p in page.pills if p.key == "w_status").set_value("h1b").run()
    page.text_area(key="w_wish").set_value("I want to change jobs freely and my wife wants to work").run()
    page.date_input(key="w_expiry").set_value(date(2001, 1, 1)).run()
    page.button(key="find").click().run()
    assert not page.exception, page.exception
    assert common.repository().load_situation()["goals"] == ["change_job", "spouse_work"]
    assert page.error and "attorney" in page.error[0].value
    assert page.expander[0].label == all_visas()["eb2_niw"]["name"] and page.expander[0].proto.expanded
    # A wish that the person takes out stays out, although the words are still there.
    page.pills(key="w_goals").set_value(["change_job"]).run()
    page.button(key="find").click().run()
    assert common.repository().load_situation()["goals"] == ["change_job"]


def test_the_choice_on_the_opening_page_goes_along():
    page = open_screen("home")
    page.pills(key="pick_status").set_value("f1").run()
    assert not page.exception and page.button(key="pick_go").label == text("front.pick_start", name="F-1 or OPT")


def test_a_new_account_on_this_page_keeps_the_situation(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "settings", lambda s=replace(common.settings(), save_data=False, database_url="postgresql://x/y"): s)
    accounts = Members(make_engine(f"sqlite:///{tmp_path / 'm.db'}"))
    monkeypatch.setattr(common, "members", lambda: accounts)
    # The page starts with the account. Somebody can look at the visa step first and come back.
    page = open_screen("start")
    page.button(key="step_open_away_visa").click().run()
    page.pills(key="w_status").set_value("l1").run()
    page.button(key="find").click().run()
    page.button(key="step_skipped_away_account").click().run()
    for key, value in (("join_name", "ana"), ("join_password", "a long password"), ("join_again", "a long password")):
        page.text_input(key=key).set_value(value)
    page.checkbox(key="join_agree").check()
    next(b for b in page.button if b.label == text("history.join")).click().run()
    assert not page.exception, page.exception
    number = page.session_state["member"]["id"]
    assert accounts.data(number).load_situation()["status"] == "l1"
    # Deleting the account takes the situation with it.
    accounts.data(number).delete_everything()
    assert accounts.data(number).load_situation() == paths.empty()
