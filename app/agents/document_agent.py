"""Document Intelligence Agent: reads a file with the LLM, then checks every quote without it."""
from app.agents import prompt
from app.domain.guard import for_ai
from app.domain.models import DocumentFacts
from app.services.cv_parser import hide_contact_details
from app.services.evidence_service import documented_claims, quote_exists

# About 4,000 tokens, which keeps one file inside Groq's free per-minute limit.
MAX_CHARACTERS = 16000


def read_document(llm, text: str, claims: dict) -> dict:
    """Extract facts from one uploaded file. Facts whose quote is not in the file are dropped."""
    safe_text = for_ai(hide_contact_details(text))[:MAX_CHARACTERS]
    claim_list = "\n".join(f"- {key}: {value['look_for']}" for key, value in claims.items())
    facts = llm.structured(prompt("document").format(claims=claim_list), f"<document>\n{safe_text}\n</document>", DocumentFacts)
    kept = [f.model_dump() for f in facts.facts if quote_exists(f.quote, safe_text)]
    return {"degree": None if facts.highest_degree == "not_stated" else facts.highest_degree,
            "field": facts.field_of_study, "years": facts.years_experience,
            "quotes": kept, "dropped": len(facts.facts) - len(kept),
            "cut": len(text) > MAX_CHARACTERS}


def run(state: dict) -> dict:
    """In the workflow this agent only collects what the person confirmed."""
    return {"documented": sorted(documented_claims(state.get("documents", [])))}
