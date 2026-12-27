"""Reads the monthly Visa Bulletin and compares two of them. Plain functions only: no screens, no network.

The State Department publishes the same two employment tables every month: final action dates first, dates for filing after them.
A text that does not look exactly like that is refused, because a wrong date is worse than an old one.
"""
import calendar
import re
from datetime import date

# The rows and columns that this app uses, with the names they have in the bulletin.
ROWS = {"eb1": "1st", "eb2": "2nd", "eb3": "3rd", "eb3_other": r"Other\s+Workers"}
COUNTRIES = ("other", "china", "india", "mexico", "philippines")
CHARTS = ("final", "filing")
MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}
SHORT = [name.upper() for name in calendar.month_abbr]
# One cell: a date such as 01OCT23, C for "current" or U for "unauthorized".
CELL = r"(\d{2}[A-Z]{3}\d{2}|C|U)"
# The two words that can stand in place of a date in our own files.
OPEN, CLOSED = "No line", "Unavailable"


class BulletinError(ValueError):
    """The text is not a complete Visa Bulletin. The message is the key of the explanation on screen."""


def show_cell(cell: str) -> str:
    """01OCT23 becomes 1 Oct 2023, and C becomes No line."""
    if cell in ("C", "U"):
        return OPEN if cell == "C" else CLOSED
    if cell[2:5] not in SHORT:
        raise BulletinError("bad_date")
    try:
        day = date(2000 + int(cell[5:]), SHORT.index(cell[2:5]), int(cell[:2]))
    except ValueError:
        raise BulletinError("bad_date") from None
    return show_date(day)


def show_date(day: date) -> str:
    """The way our files write a date, such as 1 Oct 2023."""
    return f"{day.day} {calendar.month_abbr[day.month]} {day.year}"


def read_date(value: str) -> date:
    """The other way round. "No line" is later than every date, and "Unavailable" is earlier than every date."""
    if value in (OPEN, CLOSED):
        return date.max if value == OPEN else date.min
    match = re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})", str(value))
    if not match or match.group(2) not in calendar.month_abbr:
        raise ValueError(f"not a date: {value}")
    return date(int(match.group(3)), list(calendar.month_abbr).index(match.group(2)), int(match.group(1)))


def month_of(bulletin: dict) -> tuple[int, int]:
    """The year and the month of a bulletin."""
    name, _, year = bulletin["month"].partition(" ")
    return int(year), MONTHS[name.lower()]


def next_month(bulletin: dict) -> tuple[int, int]:
    """The year and the month that come after this bulletin."""
    year, month = month_of(bulletin)
    return (year + 1, 1) if month == 12 else (year, month + 1)


def address(year: int, month: int) -> str:
    """The official page of one bulletin. The folder is the fiscal year, which starts in October."""
    name = calendar.month_name[month].lower()
    return ("https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin/"
            f"{year + (month >= 10)}/visa-bulletin-for-{name}-{year}.html")


def parse(text: str) -> dict:
    """Read a whole bulletin, also when it was pasted without line breaks."""
    text = re.sub(r"\s+", " ", text)
    title = re.search(rf"visa bulletin for ({'|'.join(MONTHS)}) (20\d\d)", text, flags=re.I)
    if not title:
        raise BulletinError("no_month")
    # The first section names the month again. Both have to agree, because a page also links to other months.
    again = re.search(rf"immigrant numbers during ({'|'.join(MONTHS)})\b", text, flags=re.I)
    if again and again.group(1).lower() != title.group(1).lower():
        raise BulletinError("two_months")
    # The columns must stand in the order we expect, once above each table.
    heads = re.findall(r"china.{0,40}?india.{0,20}?mexico.{0,20}?philippines\s*1st\b", text, flags=re.I)
    if len(heads) != len(CHARTS):
        raise BulletinError("tables_changed")
    lines = {}
    for line, name in ROWS.items():
        found = re.findall(rf"\b{name}\s+" + r"\s+".join([CELL] * len(COUNTRIES)) + r"(?!\w)", text)
        if len(found) != len(CHARTS):
            raise BulletinError("tables_changed")
        lines[line] = {chart: dict(zip(COUNTRIES, map(show_cell, cells))) for chart, cells in zip(CHARTS, found)}
    year, month = int(title.group(2)), MONTHS[title.group(1).lower()]
    return {"month": f"{calendar.month_name[month]} {year}", "valid_until": date(year, month, calendar.monthrange(year, month)[1]).isoformat(),
            "url": address(year, month), "lines": lines}


def changes(old: dict, new: dict) -> list[dict]:
    """Every date that is different, with the direction it moved."""
    moved = []
    for line in ROWS:
        for chart in CHARTS:
            for country in COUNTRIES:
                before, after = old["lines"][line][chart][country], new["lines"][line][chart][country]
                if before != after:
                    moved.append({"line": line, "chart": chart, "country": country, "before": before, "after": after,
                                  "direction": "forward" if read_date(after) > read_date(before) else "back"})
    return moved
