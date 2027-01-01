"""Connects the rules in domain/paths.py with the resource files and the uploaded resume."""
from datetime import date

from app.domain import paths
from app.domain.bulletin import CLOSED, OPEN
from app.domain.evidence import find_claims
from app.domain.quality import FRESH_DAYS
from app.resources import load, text
from app.services.bulletin_service import out_of_date
from app.services.case_service import criteria
from app.services.checklist_service import all_visas


def facts() -> dict:
    """Everything in paths.yaml."""
    return load("paths")


def resume_record(documents: list[dict]) -> dict | None:
    """What the uploaded resumes say, or None without a resume. Fixed rules only, so no text leaves the app."""
    resumes = [d["text"] for d in documents if d["kind"] == "resume"]
    return paths.record(find_claims("\n".join(resumes), criteria())) if resumes else None


def suggestions(situation: dict, documents: list[dict]) -> list[dict]:
    """The visa types for this person, best group first."""
    kinds = {key: visa["kind"] for key, visa in all_visas().items()}
    status = facts()["statuses"].get(situation["status"], {})
    return paths.suggest(facts()["visas"], kinds, situation, resume_record(documents), status.get("same", ""))


def waiting_line(visa: str, birth: str | None) -> str | None:
    """The date of the Visa Bulletin for this green card and country of birth, or None when it is unknown or too old."""
    line = all_visas()[visa].get("line")
    if not (line and birth) or out_of_date():
        return None
    return load("bulletin")["lines"][line]["final"][birth]


def needs_recheck(today: date | None = None) -> bool:
    """True when nobody compared paths.yaml with the official pages for a while."""
    return ((today or date.today()) - date.fromisoformat(str(facts()["checked"]))).days > FRESH_DAYS


def reasons(result: dict) -> list[str]:
    """Why a visa type is in its group, in words."""
    rule = facts()["visas"][result["visa"]]["basis"]
    lines = []
    if rule != "none":
        key = "unknown" if result["basis"] == "unknown" else f"{result['basis']}_{rule}"
        lines.append(text(f"start.basis.{key}", **result["numbers"]))
    if result["visa"] == "eb2_niw":
        lines.append(text("start.niw_note"))
    lines += [text(f"start.missing.{fact}") for fact in result["missing"]]
    return lines + ([text("start.held")] if result["held"] else [])


def line_words(visa: str, birth: str | None) -> str:
    """The waiting line of a green card in one sentence."""
    if not birth:
        return text("start.line_unknown")
    day = waiting_line(visa, birth)
    if day is None:
        return text("assessment.line_old", month=load("bulletin")["month"])
    return text({OPEN: "start.line_none", CLOSED: "start.line_closed"}.get(day, "start.line"), date=day)
