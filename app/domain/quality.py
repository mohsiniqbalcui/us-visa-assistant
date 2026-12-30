"""The data quality checks. A change of the rules has to pass them before a person is even asked to approve it.

Plain functions only. Each check gives one line: its id, "passed", "look" or "failed", and what it found.
"look" means unusual but possible, so a person should compare it with the official page.
"""
import calendar
import re
from datetime import date
from urllib.parse import urlparse

from app.domain.bulletin import CHARTS, COUNTRIES, ROWS, changes, month_of, next_month, read_date

# A date that moves further than this in one month is possible but rare. Our guess.
BIG_MOVE_DAYS = 550
# The app asks for a recheck when a source was last read longer ago than this.
FRESH_DAYS = 45


def result(check: str, failed: list[str] = (), look: list[str] = ()) -> dict:
    """One line of the quality report."""
    return {"check": check, "state": "failed" if failed else "look" if look else "passed", "found": [*failed, *look]}


def cells(bulletin: dict) -> list[tuple[str, str]]:
    """Every date of a bulletin with a name for the report. A missing one has an empty value."""
    lines = bulletin.get("lines") or {}
    return [(f"{line} {chart} {country}", str(((lines.get(line) or {}).get(chart) or {}).get(country) or ""))
            for line in ROWS for chart in CHARTS for country in COUNTRIES]


def check_bulletin(new: dict, old: dict | None = None) -> list[dict]:
    """The checks for one Visa Bulletin. With the old one, also whether the step between them makes sense."""
    missing = [name for name, value in cells(new) if not value]
    missing += [field for field in ("month", "valid_until", "url") if not new.get(field)]
    report = [result("dates_complete", missing)]
    if missing:
        return report

    unreadable = []
    for name, value in cells(new):
        try:
            read_date(value)
        except ValueError:
            unreadable.append(f"{name}: {value}")
    try:
        year, month = month_of(new)
        if date.fromisoformat(str(new["valid_until"])) != date(year, month, calendar.monthrange(year, month)[1]):
            unreadable.append(f"{new['month']}: {new['valid_until']}")
    except (KeyError, ValueError):
        unreadable.append(str(new["month"]))
    report.append(result("dates_readable", unreadable))
    if unreadable:
        return report

    # A cut-off date in the future, or a filing date before the final action date, means that something was mixed up.
    odd = [f"{name}: {value}" for name, value in cells(new) if date.max > read_date(value) > date.fromisoformat(str(new["valid_until"]))]
    odd += [f"{line} {country}" for line in ROWS for country in COUNTRIES
            if read_date(new["lines"][line]["filing"][country]) < read_date(new["lines"][line]["final"][country])]
    report.append(result("dates_make_sense", odd))
    if old:
        # An older month would bring back old rules. A skipped month is fine, because only the newest one counts.
        report.append(result("month_is_newer", [] if month_of(new) >= next_month(old) else [new["month"]]))
        jumps = []
        for change in changes(old, new):
            before, after = read_date(change["before"]), read_date(change["after"])
            special = {before, after} & {date.min, date.max}
            if special or change["direction"] == "back" or (after - before).days > BIG_MOVE_DAYS:
                jumps.append(f"{change['line']} {change['chart']} {change['country']}: {change['before']} > {change['after']}")
        report.append(result("moves_are_normal", look=jumps))
    return report


def check_sources(headers: dict[str, dict], visas: set[str], hosts: list[str], today: date) -> list[dict]:
    """The checks for the official sources. headers maps each file to what stands at its top."""
    links, dates, old, unknown, covered = [], [], [], [], set()
    for name, header in headers.items():
        parts = urlparse(str(header.get("url", "")))
        if parts.scheme != "https" or parts.hostname not in hosts:
            links.append(f"{name}: {header.get('url', '')}")
        named = set(header.get("visas") or ["eb2_niw"])
        unknown += [f"{name}: {v}" for v in sorted(named - visas)]
        covered |= named
        try:
            checked = date.fromisoformat(str(header.get("accessed", "")))
        except ValueError:
            dates.append(f"{name}: {header.get('accessed', '')}")
            continue
        if checked > today:
            dates.append(f"{name}: {checked}")
        elif (today - checked).days > FRESH_DAYS:
            old.append(f"{name}: {checked}")
    return [result("links_are_official", links), result("check_dates_valid", dates), result("visas_have_sources", unknown + sorted(visas - covered)),
            result("sources_are_fresh", look=old)]


def check_agreement(bulletin: dict, texts: dict[str, str]) -> list[dict]:
    """The search must not quote another month than the tables show. texts holds the bulletin files of the knowledge base."""
    other = [name for name, body in texts.items() if set(re.findall(r"In the (\w+ \d{4}) Visa Bulletin", body)) != {bulletin["month"]}]
    return [result("months_agree", other if texts else [bulletin["month"]])]


def passed(report: list[dict]) -> bool:
    """True when nothing failed. Unusual points are allowed, because a person still looks at them."""
    return all(line["state"] != "failed" for line in report)
