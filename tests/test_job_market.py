"""Job market insights: the page, the summary file and the Databricks notebook fit together."""
import json
import re

import pytest

from app.resources import text
from app.services import job_market_service as service
from tests.conftest import ROOT
from tests.test_screens import open_screen, private_setup  # noqa: F401  the fixture runs by itself

NOTEBOOK = (ROOT / "databricks" / "job_market_insights.py").read_text(encoding="utf-8")


def line(name, cases, pay=100000):
    """One made-up line of the summary."""
    return {"name": name, "cases": cases, "jobs": cases, "pay_low": pay, "pay_middle": pay, "pay_high": pay}


def sample() -> dict:
    """A made-up summary in the shape that the notebook writes."""
    jobs = [{**line("", 50), "soc_code": "15-1252", "title": "Software Developers", "employers": [line("Acme *Inc*", 9)], "states": [line("TX", 30)]},
            {**line("", 4, None), "soc_code": "29-1123", "title": "Physical Therapists", "employers": [], "states": []}]
    part = {"decisions": {"certified": 54, "denied": 6, "withdrawn": 3}, "all": line("", 54), "occupations": jobs,
            "states": [line("TX", 30)], "employers": [line("Acme", 9)]}
    return {"version": 1, "made_at": "2026-12-30", "fiscal_year": 2026, "source": "https://www.dol.gov/", "files": ["a.xlsx"],
            "quality": [{"program": "perm", "check": "no_state", "value": 0.01, "limit": 0.08, "result": "passed"}], "programs": {"perm": part, "lca": part}}


@pytest.mark.parametrize("mode", ["simple", "professional"])
def test_the_page_shows_the_numbers_and_the_limits(mode, monkeypatch):
    monkeypatch.setattr(service, "read_summary", sample)
    app = open_screen("job_market", mode=mode)
    assert "$100,000" in [m.value for m in app.metric]
    # The warning is the same in both modes.
    assert text("job_market.limits") in [w.value for w in app.warning]
    # Too few cases give words and never an invented pay.
    app.selectbox(key="market_job_perm").set_value("29-1123").run()
    assert not app.exception and text("job_market.few") in [m.value for m in app.metric]
    app.segmented_control(key="market_program").set_value("lca").run()
    assert not app.exception


def test_an_unusable_summary_is_refused(tmp_path):
    assert service.read_summary(tmp_path / "missing.json") is None
    for name, content in (("old", {**sample(), "version": 99}), ("empty", {}), ("list", [])):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(content))
        assert service.read_summary(path) is None
    good = tmp_path / "good.json"
    good.write_text(json.dumps(sample()))
    assert service.read_summary(good)["fiscal_year"] == 2026


def test_denied_cases_count_and_withdrawn_ones_do_not():
    assert service.share_certified({"certified": 9, "denied": 1, "withdrawn": 90}) == 0.9
    assert service.share_certified({}) is None


def test_every_check_of_the_notebook_has_words():
    names = set(re.findall(r'\("(repeated_rows|no_state|other_year)"', NOTEBOOK))
    names |= {f"no_{n}" for n in re.findall(r'\("(status|date|occupation|usable_pay)", "', NOTEBOOK)}
    names |= {f"{n}_against_official" for n in ("decided", "certified")}
    assert names == set(text("job_market.checks"))


def test_the_notebook_leaves_out_contact_details():
    columns = NOTEBOOK[NOTEBOOK.index("COLUMNS = {"):NOTEBOOK.index("# How many of each pay unit")]
    assert not re.search(r"POC|EMAIL|PHONE|ATTORNEY|ATTY|FEIN", columns)


def test_the_cleaning_on_a_real_spark(tmp_path):
    """Runs the cleaning step of the notebook. It needs pyspark and Java, so it is skipped where they are missing."""
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.master("local[1]").config("spark.sql.ansi.enabled", "true").config("spark.ui.enabled", "false").getOrCreate()
    # Only the settings and the functions of step 3, without the parts that read files or write tables.
    settings, step3 = NOTEBOOK[NOTEBOOK.index("# Settings:"):NOTEBOOK.index("# Step 1:")], NOTEBOOK[NOTEBOOK.index("# Step 3:"):NOTEBOOK.index("parts = [clean(")]
    space = {"spark": spark}
    exec(compile(settings + step3, "notebook", "exec"), space)
    names = ["case_number", "status", "decision_date", "employer", "job_title", "soc_code", "soc_title", "city", "state", "pay_from", "pay_to", "pay_unit"]
    rows = [["1", "Certified-Expired", "1/31/2026", "Acme, Inc.", "Dev", "15-1252.00", "Software Developers", "AUSTIN", "TEXAS", "$60.00", None, "Hour"],
            ["2", "Certified", "46053", "ACME INC", "Dev", "15-1252", "Software Developers", "AUSTIN", "TX", "120000", None, "Hour"],
            ["3", "Certified", "2025-10-01 00:00:00", "Beta LLC", "Dev", "", None, None, "Roving", "4,000.50", None, "Bi-Weekly"],
            ["3", "Certified - Withdrawn", "2025-12-01", "Beta LLC", "Dev", "", None, None, "Roving", "4,000.50", None, "Bi-Weekly"]]
    raw = spark.createDataFrame(rows, ", ".join(f"{n} string" for n in names))
    found = {r["case_number"]: r for r in space["newest"](space["clean"](raw, "perm")).collect()}
    # Hourly pay becomes yearly pay, all three kinds of dates work, and both spellings are one employer.
    assert found["1"]["pay"] == 124800 and found["1"]["status"] == "certified" and found["1"]["state"] == "TX" and found["1"]["soc_code"] == "15-1252"
    assert str(found["1"]["decision_date"]) == str(found["2"]["decision_date"]) == "2026-01-31" and found["1"]["employer_key"] == found["2"]["employer_key"]
    # A yearly amount marked as hourly is dropped, and only the last decision of a case stays.
    assert found["2"]["pay"] is None and found["3"]["status"] == "withdrawn" and found["3"]["pay"] == 104013 and found["3"]["state"] is None
    assert len(found) == 3 and found["3"]["fiscal_year"] == 2026
