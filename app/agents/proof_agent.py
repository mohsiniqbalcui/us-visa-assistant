"""Proof Agent: compares every claim with the documents. No LLM, so the same files always give the same result."""
from app.domain.evidence import check_all, unused_documents


def run(state: dict, criteria: dict) -> dict:
    findings = check_all(state["claims"], state["documents"], criteria, state["name"])
    return {"findings": findings, "unused": unused_documents(findings, state["documents"])}
