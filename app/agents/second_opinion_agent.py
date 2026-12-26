"""Second Opinion Agent: the LLM looks for mistakes in the result of the fixed rules.

It can only raise a doubt for the human reviewer. It never changes a status or a score.
"""
from app.agents import prompt
from app.agents.assessment_agent import breaks_promise_rule
from app.domain.guard import for_ai
from app.domain.models import Doubts
from app.llm.base import LLMError
from app.services.cv_parser import hide_contact_details

# Enough for one normal case without passing Groq's free per-minute limit.
MAX_FINDINGS, MAX_PASSAGE = 25, 600


def run(state: dict, llm, criteria: dict) -> dict:
    # A claim without a document has nothing to compare.
    to_check = [f for f in state["findings"] if f["status"] != "missing"][:MAX_FINDINGS]
    if llm is None or state["ai_error"] or not to_check:
        return {"doubts": {}, "ai_checked": False}
    # The guardrails are only ever off in the demo with made-up files, see case_service.check_case.
    guarded = state.get("guarded", True)
    outside = for_ai if guarded else str
    lines = [f"<item id=\"{f['id']}\" status=\"{f['status']}\" about=\"{criteria[f['criterion']]['label']}\">\n"
             f"<claim>{outside(f['text'])}</claim>\n<document>{outside(f['passage'])[:MAX_PASSAGE]}</document>\n</item>" for f in to_check]
    items = hide_contact_details("\n".join(lines)) if guarded else "\n".join(lines)
    try:
        reply = llm.structured(prompt("second_opinion"), items, Doubts)
    except LLMError as error:
        return {"doubts": {}, "ai_checked": False, "ai_error": error.kind}
    known = {f["id"] for f in to_check}
    # Drop doubts about findings that do not exist and texts that predict a decision.
    return {"ai_checked": True, "doubts": {d.finding: d.reason for d in reply.doubts
                                           if d.finding in known and d.reason.strip() and not (guarded and breaks_promise_rule(d.reason))}}
