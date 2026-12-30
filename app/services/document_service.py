"""The one way for a file to get into the app. The upload form and the red team both use it, so the attacks test the real path."""
from app.domain.evidence import claims_in, resume_lines
from app.domain.guard import instruction_alerts
from app.domain.intake import document_type, find_twin, part_of
from app.resources import load
from app.services.cv_parser import hide_contact_details, read_file


def read_upload(filename: str, data: bytes) -> tuple[str, list[dict]]:
    """The visible text without contact details, and the hidden text that was left out."""
    content, hidden = read_file(filename, data)
    return hide_contact_details(content), hidden


def make_document(name: str, kind: str, content: str, hidden: list[dict] | None = None) -> dict:
    """One document as the screens and the agents know it, with every warning about it."""
    return {"name": name, "kind": kind, "text": content, "claims": [], "quotes": [], "degree": None,
            "alerts": (hidden or []) + instruction_alerts(content)}


def sort_document(name: str, content: str, candidates: list[str]) -> tuple[str, str]:
    """What the file probably is, such as "letter", and where it belongs: resume, proof or own."""
    settings, criteria = load("document_types"), load("criteria")["criteria"]
    claims = {c for line in resume_lines(content) for c in claims_in(line, criteria)}
    kind = document_type(content, settings, name, len(claims))
    return kind, part_of(kind, content, candidates, settings)


def twin(name: str, content: str, documents: list[dict]) -> tuple[str, str]:
    """An earlier file with the same or nearly the same words. A file with the same name is replaced, so it is no twin."""
    return find_twin(content, [d for d in documents if d["name"] != name])
