"""The Visa Bulletin that the app uses, in words and as files. Every date comes from app/resources/bulletin.yaml."""
from datetime import date
from pathlib import Path

import yaml

from app.domain.bulletin import CLOSED, OPEN, month_of, read_date
from app.resources import load, text

HEADER = ("# bulletin.yaml: the waiting lines of the monthly Visa Bulletin. The rule update writes this file, so do not edit it by hand.\n"
          "# final = the final action date, filing = the date for filing. See README, \"Automatic rule updates\".\n")


def out_of_date(today: date | None = None) -> bool:
    """True when the month of the bulletin has passed."""
    return (today or date.today()) > date.fromisoformat(load("bulletin")["valid_until"])


def own_line(birth: str) -> str:
    """The EB-2 waiting line for one country of birth, in one or two sentences."""
    bulletin = load("bulletin")
    day = bulletin["lines"]["eb2"]["final"][birth]
    where = text(f"assessment.born.{birth}")
    if day in (OPEN, CLOSED):
        return text("assessment.line_open_now" if day == OPEN else "assessment.line_closed", born=where, month=bulletin["month"])
    year, month = month_of(bulletin)
    waiting = (date(year, month, 1) - read_date(day)).days / 365.25
    # Half years are precise enough here, because the date moves every month.
    years = f"{max(0.5, round(waiting * 2) / 2):g}"
    return text("assessment.line_date", born=where, month=bulletin["month"], date=day, years=years)


def files(bulletin: dict, today: date) -> dict[str, str]:
    """The new content of every file that holds dates of the bulletin, by its path in the project."""
    year, month = month_of(bulletin)
    settings, words = load("pipeline"), load("pipeline")["bulletin_words"]
    written = {"app/resources/bulletin.yaml": HEADER + yaml.safe_dump(bulletin, sort_keys=False, allow_unicode=True, width=200)}
    for name, group in settings["bulletin_files"].items():
        top = {"title": words["title"].format(month=bulletin["month"], name=group["name"]),
               "short_title": words["short_title"].format(month=bulletin["month"], short=group["short"]),
               "authority": "U.S. Department of State", "collection": "visa_bulletins", "url": bulletin["url"],
               "source_current_as_of": bulletin["valid_until"], "accessed": today.isoformat(), "status": "current",
               "visas": group["visas"], "note": words["note"]}
        body = []
        for line in group["lines"]:
            for chart, chart_name in settings["charts"].items():
                names = {"line": settings["lines"][line], "chart": chart_name, "heading": settings["headings"][chart], "month": bulletin["month"]}
                body += ["", "# " + words["heading"].format(**names), words["body"].format(**names, dates=dates(bulletin["lines"][line][chart]))]
        header = yaml.safe_dump(top, sort_keys=False, allow_unicode=True, width=1000)
        written[f"knowledge_base/visa_bulletins/{year}-{month:02}_{name}.md"] = f"---\n{header}---\n" + "\n".join(body) + "\n"
    return written


def dates(cells: dict) -> str:
    """One row of a table as a sentence."""
    words, countries = load("pipeline")["bulletin_words"], load("pipeline")["countries"]
    kinds = {OPEN: "open", CLOSED: "closed"}
    return "; ".join(words[kinds.get(day, "dated")].format(country=countries[c], date=day) for c, day in cells.items())


def old_files(folder: Path, new: dict[str, str]) -> list[Path]:
    """The bulletin files of earlier months. They are removed, and the history on GitHub keeps them."""
    names = {Path(name).name for name in new}
    return [p for p in sorted((folder / "visa_bulletins").glob("*.md")) if p.name not in names]
