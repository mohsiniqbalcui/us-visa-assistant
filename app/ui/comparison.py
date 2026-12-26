"""Visa comparison: a separate match score for each visa, and apart from them one combined score."""
import streamlit as st

from app.domain import match_score
from app.resources import text
from app.services import case_service
from app.ui import common
from app.ui.evidence import warn_if_changed


def show() -> None:
    session = st.session_state
    st.title(text("comparison.title"))
    st.write(text("comparison.intro"))
    if not session.case:
        st.info(text("comparison.first_run"))
        st.page_link(session.pages["evidence"])
        return
    warn_if_changed()
    findings = session.case["state"]["findings"]
    scores = case_service.scores(findings)
    separate_scores(scores)
    combined_score(scores)
    evidence_table(findings)
    details(scores["separate"])


def score_box(title: str, score: int) -> None:
    """One score with its bar."""
    st.metric(title, text("comparison.score", score=score))
    st.progress(score)


def separate_scores(scores: dict) -> None:
    """The scores that matter: one for each visa, never mixed."""
    st.subheader(text("comparison.separate"))
    st.caption(text("comparison.not_a_chance"))
    for column, (visa, result) in zip(st.columns(len(scores["separate"])), scores["separate"].items()):
        with column.container(border=True):
            path = case_service.paths()[visa]
            score_box(path["short"], result["score"])
            st.caption(path["name"])
            st.caption(text("comparison.parts", done=result["complete"], total=len(result["groups"])))
            if result["for_a_person"]:
                st.caption(text("comparison.left_open", count=len(result["for_a_person"])))


def combined_score(scores: dict) -> None:
    """The average of all visas in its own part of the page, so nobody reads it as the score of one visa."""
    st.subheader(text("comparison.combined"))
    with st.container(border=True):
        score_box(text("comparison.combined"), scores["combined"])
        st.caption(text("comparison.combined_help"))


def evidence_table(findings: list[dict]) -> None:
    """Every point in one row, with its best status under each visa that uses it."""
    st.subheader(text("comparison.table"))
    paths = case_service.paths()
    used = {visa: {c for linked in path["items"].values() for c in linked} for visa, path in paths.items()}
    rows = []
    for criterion, words in case_service.criteria().items():
        status = match_score.best_status(findings, [criterion])
        shown = text("comparison.no_claim") if status == "none" else text(f"evidence.status.{status}")
        rows.append({text("comparison.point"): words["label"],
                     **{path["short"]: shown if criterion in used[visa] else text("comparison.not_used") for visa, path in paths.items()}})
    st.dataframe(rows, hide_index=True, width="stretch", height="content")


def details(separate: dict) -> None:
    """The parts behind each score, and the points that no document can settle."""
    st.subheader(text("comparison.details"))
    st.caption(text("comparison.how"))
    for visa, result in separate.items():
        with st.expander(case_service.paths()[visa]["name"]):
            for group in result["groups"]:
                st.markdown(f"**{text('comparison.group', title=group['title'], proven=group['proven'], need=group['need'])}**")
                for item in group["items"]:
                    mark = text("comparison.no_claim") if item["status"] == "none" else common.evidence_label(item["status"])
                    st.markdown(f"- {item['text']}: {mark}", unsafe_allow_html=True)
            if result["for_a_person"]:
                st.markdown(f"**{text('comparison.for_a_person')}**")
                st.caption(text("comparison.for_a_person_help"))
                st.markdown("\n".join(f"- {point}" for point in result["for_a_person"]))
            if visa == "eb2_niw":
                st.caption(text("comparison.niw_note"))
