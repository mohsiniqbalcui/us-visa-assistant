"""The LangGraph workflow of the case review.

claims -> proof -> second opinion -> END, then a person reviews every finding on the Reviewer screen.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import claim_agent, proof_agent, second_opinion_agent

# The order shown on screen while the workflow runs.
STEPS = ("claims", "proof", "second_opinion")


class CaseState(TypedDict, total=False):
    """The data that travels through this workflow."""
    resume: str
    documents: list[dict]   # name, kind ("proof" or "own") and text
    name: str               # the candidate, from the first line of the resume
    claims: list[dict]
    dropped: int            # AI claims whose quote is not in the resume
    findings: list[dict]
    unused: list[str]
    doubts: dict            # finding id -> what the second agent does not agree with
    guarded: bool           # False only in the demo with made-up files
    ai_checked: bool
    ai_error: str


def build_graph(llm, criteria: dict):
    """Connect the agents. The model is passed in, so tests can use their own."""
    graph = StateGraph(CaseState)
    # A node may not have the name of a state field, so each one ends in "_step".
    graph.add_node("claims_step", lambda s: claim_agent.run(s, llm, criteria))
    graph.add_node("proof_step", lambda s: proof_agent.run(s, criteria))
    graph.add_node("second_opinion_step", lambda s: second_opinion_agent.run(s, llm, criteria))
    graph.add_edge(START, "claims_step")
    graph.add_edge("claims_step", "proof_step")
    graph.add_edge("proof_step", "second_opinion_step")
    graph.add_edge("second_opinion_step", END)
    return graph.compile()
