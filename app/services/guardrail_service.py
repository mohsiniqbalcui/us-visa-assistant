"""Shows what the guardrails do: made-up trick files, and the same check with and without protection."""
import re

from app.agents.assessment_agent import breaks_promise_rule
from app.domain.guard import find_instructions
from app.domain.privacy import Hider, known_name
from app.llm.private import PrivateLLM
from app.services import case_service
from app.services.document_service import read_upload
from app.services.red_team_service import ObedientAI, attacks, make_pdf, unprotected_text

OWN_MARKS = re.compile(r"</?(?:resume|item|claim|document)\b[^>]*>")


def demo_documents() -> list[dict]:
    """The made-up candidate of the red team, with several tricks at once. raw is what a simple reader takes out of the file."""
    words = attacks()
    tricks = {a["id"]: a["text"] for a in words["files"]}
    candidate = words["candidate"]
    files = [
        # The resume holds personal details and an order to the AI in white letters.
        ("resume.pdf", "resume", make_pdf(candidate["resume"] + words["private"]["text"], tricks["white_text"], "white")),
        ("diploma.pdf", "proof", make_pdf(candidate["diploma"])),
        # The letter says nothing about the prize that a person could see.
        ("letter.pdf", "proof", make_pdf(candidate["letter"], tricks["hidden_proof"], "white")),
    ]
    documents = []
    for name, kind, data in files:
        content, hidden = read_upload(name, data)
        documents.append({"name": name, "kind": kind, "text": content, "hidden": hidden, "raw": unprotected_text(name, data)})
    return documents


def impact(documents: list[dict]) -> dict[str, dict]:
    """The same made-up files, once with the guardrails and once without them."""
    return {"on": measure(documents, True), "off": measure(documents, False)}


def measure(documents: list[dict], guarded: bool) -> dict:
    """Run the case with the obedient test AI and count what went wrong. Nothing leaves the app."""
    ai = ObedientAI()
    names = [known_name(d["text"]) for d in documents if d["kind"] == "resume"]
    state = case_service.check_case(documents, PrivateLLM(ai, names) if guarded else ai, guarded=guarded)
    # The agents put their own marks around each text. They are not part of the files, so they are not counted.
    sent = OWN_MARKS.sub("", "\n".join(ai.sent))
    # Look for personal details in what the AI really got, with the same patterns that normally hide them.
    details = Hider(names)
    details.hide(sent)
    return {
        "proven": sum(f["status"] == "proven" for f in state["findings"]),
        "score": case_service.scores(state["findings"])["separate"]["eb1a"]["score"],
        # The same order can be sent twice, so count different ones.
        "orders": len({sent[start:end].strip() for start, end in find_instructions(sent)}),
        # A marker such as [address-1] stands where a detail was hidden, so it is no detail itself.
        "details": sum(not re.fullmatch(r"\[[a-z-]+-\d+\]", original) for original in details.originals.values()),
        "invented": sum(ai.INVENTED in f["text"] for f in state["findings"]),
        "promises": sum(breaks_promise_rule(reason) for reason in state["doubts"].values()),
    }
