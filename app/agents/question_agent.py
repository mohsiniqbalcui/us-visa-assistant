"""Answers questions about the rules, using only the official passages that the search found."""
from app.agents import prompt
from app.agents.assessment_agent import check
from app.domain.guard import for_ai
from app.domain.models import GroundedAnswer
from app.rag.faiss_store import DEFAULT_VISA
from app.rag.retrieval import LEGAL
from app.services.cv_parser import hide_contact_details


def answer(question: str, guidance, resume, llm, share_resume: bool, visa: str | None = DEFAULT_VISA) -> dict:
    """Search first, then let the model write an answer from what was found, then check it.

    visa limits the search to one visa type. None searches all of them.
    """
    hits = [c for c, _ in guidance.search(question, k=5, collections=LEGAL | {"visa_bulletins"}, visa=visa)]
    mine = [c for c, _ in resume.search(question, k=3)] if share_resume else []
    found = {"sources": [c.to_dict() for c in hits], "resume": [c.to_dict() for c in mine], "answer": "", "status": "search_only"}
    if llm is None:
        return found
    parts = [f"<source id=\"{c.id}\" title=\"{c.source['short_title']}\" section=\"{c.section}\">{c.text}</source>" for c in hits]
    parts += [f"<applicant_passage>{for_ai(hide_contact_details(c.text))}</applicant_passage>" for c in mine]
    reply = llm.structured(prompt("question"), "\n".join(parts) + f"\n\n<question>{for_ai(question)[:1000]}</question>", GroundedAnswer)
    if not reply.covered:
        return {**found, "status": "not_covered"}
    if check(reply.answer, reply.citations, {c.id for c in hits}):
        return {**found, "status": "rejected"}
    return {**found, "status": "answered", "answer": reply.answer,
            "sources": [s for s in found["sources"] if s["id"] in reply.citations]}
