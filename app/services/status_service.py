"""Reads the status of the last rule update, and runs the quality checks on the rules this app uses right now."""
import json
import urllib.request
from datetime import date
from pathlib import Path

from app.domain import quality
from app.domain.bulletin import BulletinError, changes, parse
from app.rag.ingestion import read_source, source_files
from app.resources import load
from app.services.checklist_service import all_visas

MAX_BYTES = 1024 * 1024
# What the status page cannot do without. Another form of the file is treated like no file.
NEEDED = {"started": str, "steps": list, "sources": list, "attention": list, "changes": list, "quality": list, "history": list}


def read_status(url: str) -> dict | None:
    """The report of the last run, or None when there is none yet or the site does not answer."""
    if not url.startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(url, timeout=5) as answer:
            status = json.loads(answer.read(MAX_BYTES))
    except (OSError, ValueError):
        return None
    good = isinstance(status, dict) and all(isinstance(status.get(k), kind) for k, kind in NEEDED.items())
    return status if good else None


def live_checks(folder: Path, today: date | None = None) -> list[dict]:
    """The quality checks on the files of this app, not on a report about them."""
    sources = {p.relative_to(folder).as_posix(): read_source(p) for p in source_files(folder)}
    texts = {n: body for n, (header, body) in sources.items() if header["collection"] == "visa_bulletins" and header["status"] == "current"}
    bulletin = load("bulletin")
    return [*quality.check_bulletin(bulletin), *quality.check_agreement(bulletin, texts),
            *quality.check_sources({n: h for n, (h, _) in sources.items()}, set(all_visas()), load("pipeline")["official_hosts"], today or date.today())]


def try_bulletin(pasted: str) -> dict:
    """What the pipeline would do with this text. Nothing is saved, so everybody can try it."""
    try:
        new = parse(pasted)
    except BulletinError as error:
        return {"error": str(error)}
    old = load("bulletin")
    same_month = new["month"] == old["month"]
    report = quality.check_bulletin(new, None if same_month else old)
    # Dates that failed a check cannot be compared safely.
    return {"month": new["month"], "quality": report, "changes": changes(old, new), "passed": quality.passed(report)}


def example(broken: bool) -> str:
    """A made-up next bulletin for the demo. The broken one has a date in the future and loses its place in line."""
    from app.domain.bulletin import CHARTS, COUNTRIES, OPEN, ROWS, next_month, read_date
    import calendar
    bulletin = load("bulletin")
    year, month = next_month(bulletin)
    rows = {"eb1": "1st", "eb2": "2nd", "eb3": "3rd", "eb3_other": "Other Workers"}
    parts = [f"Visa Bulletin for {calendar.month_name[month]} {year}"]
    for chart in CHARTS:
        parts.append("CHINA-mainland born INDIA MEXICO PHILIPPINES")
        for line in ROWS:
            cells = []
            for country in COUNTRIES:
                value = bulletin["lines"][line][chart][country]
                day = None if value == OPEN else read_date(value)
                if day and country == "india" and line == "eb2":
                    # One line moves: a month forward, or far into the future when the example is broken.
                    day = date(year + 3, 1, 1) if broken else date(day.year + day.month // 12, day.month % 12 + 1, min(day.day, 28))
                cells.append(day.strftime("%d%b%y").upper() if day else "C")
            parts.append(f"{rows[line]} {' '.join(cells)}")
    return "\n".join(parts)
