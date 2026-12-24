"""Evidence Agent: compares the resume with the guidance in FAISS and builds the evidence table. No LLM."""
from app.rag.retrieval import compare
from app.services.evidence_service import evidence_matrix


def run(state: dict, guidance, resume, claims: dict) -> dict:
    matches = compare(resume, guidance, claims)
    return {"matches": matches, "evidence": evidence_matrix(state["result"]["strengths"], state.get("documents", []), matches)}
