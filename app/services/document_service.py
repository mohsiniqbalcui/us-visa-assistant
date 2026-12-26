"""The one way for a file to get into the app. The upload form and the red team both use it, so the attacks test the real path."""
from app.domain.guard import instruction_alerts
from app.services.cv_parser import hide_contact_details, read_file


def read_upload(filename: str, data: bytes) -> tuple[str, list[dict]]:
    """The visible text without contact details, and the hidden text that was left out."""
    content, hidden = read_file(filename, data)
    return hide_contact_details(content), hidden


def make_document(name: str, kind: str, content: str, hidden: list[dict] | None = None) -> dict:
    """One document as the screens and the agents know it, with every warning about it."""
    return {"name": name, "kind": kind, "text": content, "claims": [], "quotes": [], "degree": None,
            "alerts": (hidden or []) + instruction_alerts(content)}
