"""Visa comparison: a separate match score for each visa, and apart from them one combined score."""
import streamlit as st

from app.domain import match_score, review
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
        if st.button(text("home.open_case_review"), type="primary", key="to_evidence"):
            st.switch_page(session.pages["evidence"])
        return
    warn_if_changed()
    findings = session.case["state"]["findings"]
    log = common.repository().review_log(session.case["id"])
    final = review.reviewed(findings, log)
    before, after = case_service.scores(findings), case_service.scores(final)
    done, total = review.progress(findings, log)
    if done:
        st.caption(text("comparison.reviewed", done=done, total=total))
    separate_scores(before, after)
    combined_score(before, after)
    if common.professional():
        evidence_table(final)
        details(after["separate"])
    common.next_step("review")


def score_box(title: str, score: int, earlier: int) -> None:
    """One score with its bar. It names the earlier score when a review changed it."""
    st.metric(title, text("comparison.score", score=score))
    st.progress(score)
    if score != earlier:
        st.caption(text("comparison.before", score=earlier))


def separate_scores(before: dict, after: dict) -> None:
    """The scores that matter: one for each visa, never mixed."""
    st.subheader(text("comparison.separate"))
    st.caption(text("comparison.not_a_chance"))
    for column, (visa, result) in zip(st.columns(len(after["separate"])), after["separate"].items()):
        with column.container(border=True, height="stretch"):
            path = case_service.paths()[visa]
            score_box(path["short"], result["score"], before["separate"][visa]["score"])
            st.caption(path["name"])
            st.caption(text("comparison.parts", done=result["complete"], total=len(result["groups"])))
            if result["for_a_person"]:
                st.caption(text("comparison.left_open", count=len(result["for_a_person"])))


def combined_score(before: dict, after: dict) -> None:
    """The average of all visas in its own part of the page, so nobody reads it as the score of one visa."""
    st.subheader(text("comparison.combined"))
    with st.container(border=True):
        score_box(text("comparison.combined"), after["combined"], before["combined"])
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
