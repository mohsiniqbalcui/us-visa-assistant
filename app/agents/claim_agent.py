"""Claim Agent: reads the claims out of the resume. Fixed rules always run, and the LLM may add what they missed."""
from app.agents import prompt
from app.domain.evidence import add_claims, candidate_name, find_claims
from app.domain.guard import for_ai
from app.domain.models import ResumeClaims
from app.llm.base import LLMError
from app.services.cv_parser import hide_contact_details
from app.services.evidence_service import quote_exists

# About 4,000 tokens, which keeps one resume inside Groq's free per-minute limit.
MAX_CHARACTERS = 16000


def run(state: dict, llm, criteria: dict) -> dict:
    resume = state["resume"]
    claims = find_claims(resume, criteria)
    result = {"name": candidate_name(resume), "claims": claims, "dropped": 0, "ai_error": ""}
    if llm is None:
        return result
    # The guardrails are only ever off in the demo with made-up files, see case_service.check_case.
    guarded = state.get("guarded", True)
    text = (for_ai(hide_contact_details(resume)) if guarded else resume)[:MAX_CHARACTERS]
    names = "\n".join(f"- {key}: {words['label']}" for key, words in criteria.items() if words.get("claim"))
    try:
        reply = llm.structured(prompt("claims").format(criteria=names), f"<resume>\n{text}\n</resume>", ResumeClaims)
    except LLMError as error:
        # The rules already found most claims, so a missing model never stops the check.
        return {**result, "ai_error": error.kind}
    # A quote that is not in the resume was invented, so it is dropped.
    real = [c for c in reply.claims if not guarded or quote_exists(c.quote, text)]
    extra = [{"criterion": c.criterion, "text": " ".join(c.quote.split()), "found_by": "ai"} for c in real]
    return {**result, "claims": add_claims(claims, extra), "dropped": len(reply.claims) - len(real)}
