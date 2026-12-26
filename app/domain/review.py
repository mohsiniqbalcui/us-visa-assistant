"""The human review: decisions on findings, and a log that shows if somebody changed it afterwards.

Plain functions only. The log is a list that only grows. A new decision never overwrites an old one.
"""
import hashlib
import json

from app.domain.identity import User, may

ACTIONS = ("checked", "approved", "corrected")
# A reviewer can also say that a finding is not a real claim. It then counts for nothing.
CHOICES = ("proven", "weak", "missing", "not_a_claim")


def fingerprint(event: dict) -> str:
    """A checksum over the whole event, which includes the checksum of the event before it."""
    content = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def add_event(log: list[dict], event: dict) -> dict:
    """Finish a new event with its number and its link to the one before. The caller stores it."""
    linked = {**event, "number": len(log) + 1, "previous": log[-1]["hash"] if log else ""}
    return {**linked, "hash": fingerprint(linked)}


def log_is_intact(log: list[dict]) -> bool:
    """False when an event was changed, removed from the middle or put in another order."""
    before = ""
    for number, event in enumerate(log, start=1):
        if event["number"] != number or event["previous"] != before or event["hash"] != fingerprint(event):
            return False
        before = event["hash"]
    return True


def decide(finding: dict, choice: str, user: User | None, note: str, when: str, earlier: dict | None = None) -> dict:
    """One decision. Agreeing with the app's mark is an approval, anything else is a correction and needs a reason.

    earlier is the decision that counted until now. Raises ValueError when the role does not allow the step.
    """
    if choice not in CHOICES:
        raise ValueError("unknown choice")
    action = "approved" if choice == finding["status"] else "corrected"
    if not may(user, "approve" if action == "approved" else "correct"):
        raise ValueError("not_allowed")
    # Going back to the app's mark would undo an attorney's decision, so only another attorney may do that.
    if earlier and earlier["role"] == "attorney" and not may(user, "correct"):
        raise ValueError("attorney_decided")
    if action == "corrected" and not note.strip():
        raise ValueError("note_missing")
    return {"when": when, "reviewer": user.name, "user": user.username, "identity": "checked" if user.checked else "demo", "role": user.role,
            "action": action, "finding": finding["id"], "criterion": finding["criterion"],
            "before": earlier["after"] if earlier else finding["status"], "after": choice, "note": note.strip()}


def decisions(log: list[dict]) -> dict[str, dict]:
    """The latest decision for each finding."""
    return {e["finding"]: e for e in log if e["action"] != "checked"}


def reviewed(findings: list[dict], log: list[dict]) -> list[dict]:
    """The findings as they stand after the review. Findings that are not real claims are left out."""
    latest = decisions(log)
    result = [{**f, "status": latest[f["id"]]["after"]} if f["id"] in latest else f for f in findings]
    return [f for f in result if f["status"] != "not_a_claim"]


def progress(findings: list[dict], log: list[dict]) -> tuple[int, int]:
    """How many findings have a decision, and how many there are."""
    latest = decisions(log)
    return sum(f["id"] in latest for f in findings), len(findings)
