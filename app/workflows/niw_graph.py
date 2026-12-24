"""The LangGraph workflow.

intake -> documents -> eligibility -> evidence -> research -> prongs -> quality -> roadmap
   |                                                            ^          |
   +-> stops here if answers are missing                        +-- retry -+
"""
from langgraph.graph import END, START, StateGraph

from app.agents import (assessment_agent, document_agent, eligibility_agent, evidence_agent, intake_agent,
                        niw_prong_agent, research_agent, roadmap_agent)
from app.workflows.state import AssessmentState

# The order shown on screen while the workflow runs.
STEPS = ("intake", "documents", "eligibility", "evidence", "research", "prongs", "quality", "roadmap")


def build_graph(guidance, resume, llm, words: dict):
    """Connect the agents. The indexes and the model are passed in, so tests can use their own."""
    graph = StateGraph(AssessmentState)
    graph.add_node("intake", intake_agent.run)
    graph.add_node("documents", document_agent.run)
    graph.add_node("eligibility", eligibility_agent.run)
    graph.add_node("evidence", lambda s: evidence_agent.run(s, guidance, resume, words["claims"]))
    graph.add_node("research", lambda s: research_agent.run(s, guidance, words["gaps"]))
    graph.add_node("prongs", lambda s: niw_prong_agent.run(s, llm, words))
    graph.add_node("quality", assessment_agent.run)
    graph.add_node("roadmap", lambda s: roadmap_agent.run(s, words["gaps"]))

    graph.add_edge(START, "intake")
    # Missing answers end the run early with "not yet assessed".
    graph.add_conditional_edges("intake", intake_agent.next_step, {"complete": "documents", "incomplete": END})
    graph.add_edge("documents", "eligibility")
    graph.add_edge("eligibility", "evidence")
    graph.add_edge("evidence", "research")
    graph.add_edge("research", "prongs")
    graph.add_edge("prongs", "quality")
    # A draft that fails the check goes back once.
    graph.add_conditional_edges("quality", assessment_agent.next_step, {"retry": "prongs", "done": "roadmap"})
    graph.add_edge("roadmap", END)
    return graph.compile()
