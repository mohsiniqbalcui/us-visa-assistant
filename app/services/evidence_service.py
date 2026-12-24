"""Keeps track of which document supports which claim."""
import re


def squash(text: str) -> str:
    """Lower-case with single spaces and plain quotes, so line breaks do not hide a match."""
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"').replace("–", "-")
    return re.sub(r"\s+", " ", text).strip()


def quote_exists(quote: str, document: str) -> bool:
    """True only if the quoted words really are in the document. This catches invented quotes."""
    return len(squash(quote)) >= 12 and squash(quote) in squash(document)


def documented_claims(documents: list[dict]) -> set[str]:
    """Claims the person linked to a document. A resume is the person's own word, so it never counts."""
    return {claim for d in documents if d["kind"] == "proof" for claim in d["claims"]}


def evidence_matrix(strengths: list[str], documents: list[dict], matches: dict) -> list[dict]:
    """One row per strong claim. The status is "document", "resume" or "reported" (no trace anywhere)."""
    resumes = {d["name"] for d in documents if d["kind"] == "resume"}
    rows = []
    for claim in strengths:
        files = [d["name"] for d in documents if d["kind"] == "proof" and claim in d["claims"]]
        # Look in the linked documents first, and otherwise in the resume.
        look_in = set(files) or resumes
        found = [(q["quote"], d["name"]) for d in documents if d["name"] in look_in
                 for q in d.get("quotes", []) if q["claim"] == claim]
        found += [(p["text"], p["file"]) for p in matches.get(claim, {}).get("passages", []) if p["file"] in look_in]
        passage, passage_file = found[0] if found else ("", "")
        rule = matches.get(claim, {}).get("guidance")
        rows.append({"claim": claim, "files": files, "passage": passage, "passage_file": passage_file,
                     "status": "document" if files else "resume" if passage else "reported",
                     "rule": f"{rule['source']['short_title']}, {rule['section']}" if rule else "",
                     "url": rule["source"]["url"] if rule else ""})
    return rows
