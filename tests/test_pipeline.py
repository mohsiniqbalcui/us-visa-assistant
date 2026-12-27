"""The rule update: reading a bulletin, the quality checks, the comparison with official pages and the prepared change."""
import copy
import json
import re
import shutil
from datetime import date

import pytest

from app.domain import quality, source_check
from app.domain.bulletin import BulletinError, address, changes, next_month, parse
from app.rag.ingestion import read_source, source_files
from app.resources import load, text
from app.services import bulletin_service, status_service
from app.services.official_pages import Page
from app.services.pipeline_service import ACCEPTED, Run, describe, with_history
from tests.conftest import ROOT

# The employment tables of a bulletin, in the form in which a browser copies the page. The family tables come before them.
PAGE = """Visa Bulletin For February 2027
A. STATUTORY NUMBERS FOR PREFERENCE IMMIGRANT VISAS
This bulletin summarizes the availability of immigrant numbers during February for: "Final Action Dates"
Family-Sponsored\tAll Chargeability\tCHINA-mainland born\tINDIA\tMEXICO\tPHILIPPINES
F1\t01NOV16\t01NOV16\t01NOV16\t22MAR07\t01MAR13
A. FINAL ACTION DATES FOR EMPLOYMENT-BASED PREFERENCE CASES
Employment-based\tAll Chargeability Areas Except Those Listed\tCHINA-mainland born\tINDIA\tMEXICO\tPHILIPPINES
1st\tC\t01OCT23\t01JUN23\tC\tC
2nd\t01MAR26\t01APR22\t01MAR14\t01MAR26\t01MAR26
3rd\t15AUG24\t22JUN23\t22MAY14\t15AUG24\t15NOV23
Other Workers\t01JUN22\t01OCT19\t22MAY14\t01JUN22\t01JAN22
4th\t15DEC22\t15DEC22\t15DEC22\t15DEC22\t15DEC22
B. DATES FOR FILING OF EMPLOYMENT-BASED VISA APPLICATIONS
Employment-based\tAll Chargeability Areas Except Those Listed\tCHINA-mainland born\tINDIA\tMEXICO\tPHILIPPINES
1st\tC\t01JUL24\t01JUL24\tC\tC
2nd\t15AUG26\t01JAN23\t15JAN15\t15AUG26\t15AUG26
3rd\t01NOV24\t01APR24\t15JAN15\t01NOV24\t01JAN24
Other Workers\t01SEP22\t01OCT20\t15JAN15\t01SEP22\t01JUN22
"""
TODAY = date(2026, 12, 27)


@pytest.fixture
def old():
    """The January bulletin, fixed here so these tests do not change when a new month is approved."""
    bulletin = copy.deepcopy(parse(PAGE.replace("February", "January").replace("01MAR26", "01JAN26")))
    return bulletin


@pytest.fixture
def project(tmp_path, old):
    """A copy of the files that the pipeline reads and writes, with the January bulletin in use."""
    shutil.copytree(ROOT / "knowledge_base", tmp_path / "knowledge_base")
    (tmp_path / "app/resources").mkdir(parents=True)
    (tmp_path / ACCEPTED).unlink(missing_ok=True)
    new = bulletin_service.files(old, date(2026, 12, 24))
    for path in bulletin_service.old_files(tmp_path / "knowledge_base", new):
        path.unlink()
    for name, content in new.items():
        (tmp_path / name).write_text(content)
    # Every source was checked three days ago. Fixed dates keep these tests working after a real update.
    for path in source_files(tmp_path / "knowledge_base"):
        header = read_source(path)[0]
        content = re.sub(r"^accessed: .*$", 'accessed: "2026-12-24"', path.read_text(), flags=re.M)
        if header["collection"] == "uscis":
            content = re.sub(r"^source_current_as_of: .*$", 'source_current_as_of: "2026-12-01"', content, flags=re.M)
        path.write_text(content)
    return tmp_path


def site(project, change=None, state=None):
    """Stands in for the internet: every page holds exactly the sentences of our files."""
    change, state = change or {}, state or {}
    pages = {}
    for path in source_files(project / "knowledge_base"):
        header, body = read_source(path)
        for url in [header["url"], *header.get("also", [])]:
            current = header.get("source_current_as_of", "")
            pages[url] = pages.get(url, f'Last Reviewed/Updated: <time datetime="{current}T09:00:00Z">') + f"<p>{body}</p>"

    def read(url):
        for part, answer in state.items():
            if part in url:
                return Page(answer)
        if "visa-bulletin" in url:
            return Page("refused")
        if "versions/" in url:
            return Page("ok", json.dumps({"meta": {"latest_amendment_date": "2024-04-01"}}))
        if "renderer" in url:
            content = pages["https://www.law.cornell.edu/cfr/text/8/" + url.split("section=")[1]]
        else:
            content = pages[url]
        for before, after in change.items():
            content = content.replace(before, after)
        return Page("ok", content)
    return read


def test_a_bulletin_is_read_with_and_without_line_breaks(old):
    new = parse(PAGE)
    assert new == parse(PAGE.replace("\n", " "))
    assert new["month"] == "February 2027" and new["valid_until"] == "2027-02-28"
    assert new["lines"]["eb1"]["final"] == {"other": "No line", "china": "1 Oct 2023", "india": "1 Jun 2023", "mexico": "No line", "philippines": "No line"}
    assert new["lines"]["eb3_other"]["filing"]["philippines"] == "1 Jun 2022"
    assert [(c["country"], c["before"], c["after"], c["direction"]) for c in changes(old, new)] == \
        [(c, "1 Jan 2026", "1 Mar 2026", "forward") for c in ("other", "mexico", "philippines")]


@pytest.mark.parametrize("before,after,reason", [
    ("Visa Bulletin For February 2027", "Welcome", "no_month"),
    ("during February", "during March", "two_months"),
    ("Other Workers\t01SEP22", "Unskilled\t01SEP22", "tables_changed"),
    ("INDIA\tMEXICO", "MEXICO\tINDIA", "tables_changed"),
    ("01OCT23", "31FEB23", "bad_date"),
    ("01OCT23", "01ABC23", "bad_date"),
])
def test_a_bulletin_in_another_form_is_refused(before, after, reason):
    with pytest.raises(BulletinError, match=reason):
        parse(PAGE.replace(before, after))
    assert text(f"pipeline.bulletin_errors.{reason}")


def test_the_address_follows_the_fiscal_year(old):
    assert address(*next_month(old)).endswith("/2027/visa-bulletin-for-february-2027.html")
    # October starts a new fiscal year.
    assert "/2028/visa-bulletin-for-october-2027" in address(2027, 10)
    assert next_month({"month": "December 2027"}) == (2028, 1)


@pytest.mark.parametrize("damage,check", [
    (lambda b: b["lines"]["eb2"]["final"].pop("india"), "dates_complete"),
    (lambda b: b["lines"]["eb2"]["final"].update(india="soon"), "dates_readable"),
    (lambda b: b.update(valid_until="2027-02-27"), "dates_readable"),
    (lambda b: b["lines"]["eb2"]["filing"].update(india="1 Jan 2031"), "dates_make_sense"),
    (lambda b: b["lines"]["eb2"]["filing"].update(india="1 Jan 2014"), "dates_make_sense"),
    (lambda b: b.update(month="December 2026", valid_until="2026-12-31"), "month_is_newer"),
])
def test_bad_dates_stop_the_update(old, damage, check):
    new = parse(PAGE)
    assert quality.passed(quality.check_bulletin(new, old))
    damage(new)
    report = quality.check_bulletin(new, old)
    assert [r["check"] for r in report if r["state"] == "failed"] == [check] and not quality.passed(report)


def test_a_date_that_moves_back_asks_for_a_look(old):
    new = parse(PAGE.replace("01MAR26", "01MAR25"))
    report = quality.check_bulletin(new, old)
    assert quality.passed(report) and [r["check"] for r in report if r["state"] == "look"] == ["moves_are_normal"]


def test_bad_sources_are_found():
    good = {"url": "https://www.uscis.gov/x", "accessed": "2026-12-24", "visas": ["h1b"]}
    def states(**more):
        report = quality.check_sources({"a.md": {**good, **more}}, {"h1b"}, ["www.uscis.gov"], TODAY)
        return {r["check"] for r in report if r["state"] != "passed"}
    assert states() == set()
    assert states(url="https://www.uscis.gov.example.com/x") == {"links_are_official"}
    assert states(url="http://www.uscis.gov/x") == {"links_are_official"}
    assert states(accessed="2027-12-24") == {"check_dates_valid"}
    assert states(accessed="2026-10-01") == {"sources_are_fresh"}
    assert states(visas=["other"]) == {"visas_have_sources"}


def test_the_rules_in_use_pass_their_own_checks():
    # This is the gate for every pull request, also for one written by hand.
    report = status_service.live_checks(ROOT / "knowledge_base")
    assert quality.passed(report), report
    for line in report:
        assert text(f"pipeline.checks.{line['check']}")


def test_only_real_wording_changes_count():
    page = source_check.page_text("<p>You must be&nbsp;able to <em>demon</em>strate <b>“extraordinary”</b> ability.</p><script>x</script>")
    assert source_check.not_found("# Head\nYou must be able to demonstrate \"extraordinary\" ability.", page) == []
    assert source_check.not_found("You must be able to demonstrate exceptional ability.", page)
    assert source_check.official_date('Last Reviewed/Updated:</div><time datetime="2025-01-24T09:00:00Z">') == date(2025, 1, 24)
    assert source_check.official_date("<p>Current as of <b>December 18, 2026</b></p>") == date(2026, 12, 18)


def test_a_quiet_day_changes_nothing(project):
    run = Run(project, site(project), TODAY)
    report = run.run()
    assert [s["state"] for s in report["steps"]] == ["passed"] * 4
    assert report["files"] == [] and report["attention"] == []
    assert {s["state"] for s in report["sources"]} == {"same"}


def test_a_new_bulletin_becomes_one_change(project):
    run = Run(project, site(project), TODAY)
    report = run.run(PAGE)
    assert report["new_month"] == "February 2027" and len(report["changes"]) == 3
    before = (project / "app/resources/bulletin.yaml").read_text()
    assert "January 2027" in before  # nothing is written until somebody asks for it
    run.write()
    names = sorted(p.name for p in (project / "knowledge_base/visa_bulletins").glob("*.md"))
    assert names == ["2027-02_eb1.md", "2027-02_eb2.md", "2027-02_eb3.md"]
    assert "Most countries, 1 Mar 2026" in (project / "knowledge_base/visa_bulletins/2027-02_eb2.md").read_text()
    # The written files pass the checks and give no change the next day.
    again = Run(project, site(project), TODAY)
    assert again.old == run.new and again.run(PAGE)["changes"] == []
    words = describe(report)
    assert "| EB-2, final action date | Most countries | 1 Jan 2026 | 1 Mar 2026 |" in words and "Merge pull request" in words


def test_a_bad_bulletin_never_becomes_a_change(project):
    run = Run(project, site(project), TODAY)
    report = run.run(PAGE.replace("15JAN15", "15JAN35"))
    assert [s["state"] for s in report["steps"]] == ["passed", "passed", "failed", "skipped"]
    assert report["files"] == [] and "Stopped by the check" in describe(report)
    run.write()
    assert "January 2027" in (project / "app/resources/bulletin.yaml").read_text()


def test_the_bulletin_is_only_asked_for_when_it_is_due(project):
    assert Run(project, site(project), date(2027, 1, 20)).run()["attention"] == []
    late = Run(project, site(project), date(2027, 1, 21)).run()
    assert [a["kind"] for a in late["attention"]] == ["bulletin_due"] and "february-2027" in describe(late)


def test_changed_wording_needs_a_person_and_is_not_renewed(project):
    sentence = "No offer of employment or labor certification is required."
    read = site(project, {sentence: "An offer of employment is now required."})
    # A month later the other sources get a new date, and this one keeps its old date.
    run = Run(project, read, date(2027, 1, 25))
    report = run.run(PAGE)
    changed = [s for s in report["sources"] if s["state"] == "changed"]
    assert [s["file"] for s in changed] == ["uscis/eb1_overview.md"] and changed[0]["lost"] == [sentence]
    assert sentence in describe(report)
    run.write()
    assert 'accessed: "2026-12-24"' in (project / "knowledge_base/uscis/eb1_overview.md").read_text()
    assert 'accessed: "2027-01-25"' in (project / "knowledge_base/uscis/eb2_overview.md").read_text()
    # Accepted differences are no news the next time.
    from app.services.pipeline_service import accept
    accept(run)
    assert {s["state"] for s in Run(project, read, date(2027, 1, 25)).run()["sources"]} == {"same"}


def test_a_new_official_date_with_the_same_words_is_proposed(project):
    path = project / "knowledge_base/uscis/eb1_overview.md"
    path.write_text(path.read_text().replace("2026-12-01", "2026-11-30"))
    read = site(project, {"2026-11-30": "2026-12-26"})
    run = Run(project, read, TODAY)
    report = run.run()
    assert [s["file"] for s in report["sources"] if s["state"] == "newer"] == ["uscis/eb1_overview.md"]
    run.write()
    assert read_source(path)[0]["source_current_as_of"] == "2026-12-26"


def test_problems_of_a_site_are_named(project):
    broken = Run(project, site(project, state={"o-1-visa": "gone"}), TODAY).run()
    assert [a["kind"] for a in broken["attention"]] == ["broken_link"]
    refused = Run(project, site(project, state={"uscis.gov": "refused"}), TODAY).run()
    assert {s["state"] for s in refused["sources"] if s["file"].startswith("uscis/")} == {"unread"}
    # Without any page the run stops, so a broken connection never looks like a good day.
    offline = Run(project, lambda url: Page("no_answer"), TODAY).run()
    assert [s["state"] for s in offline["steps"]] == ["failed", "skipped", "skipped", "skipped"]


def test_the_status_keeps_a_history_without_long_texts(project):
    report = Run(project, site(project), TODAY).run()
    first = with_history(report, None)
    assert len(with_history(report, first)["history"]) == 2 and all("lost" not in s for s in first["sources"])


def test_the_status_file_is_checked(monkeypatch):
    import io
    for content, good in ((b"not json", False), (b"[]", False), (b'{"started": "x"}', False),
                          (json.dumps({k: kind() for k, kind in status_service.NEEDED.items()}).encode(), True)):
        monkeypatch.setattr(status_service.urllib.request, "urlopen", lambda url, timeout, content=content: io.BytesIO(content))
        assert (status_service.read_status("https://x.example") is not None) == good
    assert status_service.read_status("file:///etc/passwd") is None


@pytest.mark.parametrize("birth", ["india", "china", "other"])
def test_the_waiting_line_follows_the_bulletin(birth, monkeypatch):
    assert load("bulletin")["month"] in bulletin_service.own_line(birth)
    new = parse(PAGE)
    for value, words in (("No line", "no EB-2 waiting line"), ("Unavailable", "no EB-2 visas"), ("1 Feb 2025", "about 2 years")):
        new["lines"]["eb2"]["final"][birth] = value
        monkeypatch.setattr(bulletin_service, "load", lambda name: new)
        assert words in bulletin_service.own_line(birth)


def test_the_examples_do_what_their_buttons_say():
    good, bad = (status_service.try_bulletin(status_service.example(broken)) for broken in (False, True))
    assert good["passed"] and good["changes"]
    assert not bad["passed"]


def test_findings_are_shown_in_words():
    from app.services.pipeline_service import in_words
    assert in_words("eb2 final india: 1 Mar 2014 > 1 Jan 2030") == "EB-2, final action date, India: 1 Mar 2014 > 1 Jan 2030"
    assert in_words("eb3_other china") == "EB-3 other workers, Mainland China"
    assert in_words("uscis/a.md: http://x") == "uscis/a.md: http://x"
