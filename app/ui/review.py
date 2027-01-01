"""Reviewer: a person approves or corrects every finding, and each step goes into a log."""
import json

import streamlit as st

from app.domain import review
from app.domain.identity import User, may
from app.resources import text
from app.services import case_service
from app.ui import common, sign_in
from app.ui.evidence import finding_text, warn_if_changed


def show() -> None:
    session = st.session_state
    st.title(text("review.title"))
    st.write(text("review.intro"))
    if not session.case:
        st.info(text("review.first_run"))
        if st.button(text("home.open_case_review"), type="primary", key="to_evidence"):
            st.switch_page(session.pages["evidence"])
        return
    warn_if_changed()
    user = sign_in.gate()
    if user is None:
        return
    state, log = session.case["state"], common.repository().review_log(session.case["id"])
    done, total = review.progress(state["findings"], log)
    st.progress(done / total if total else 1.0, text=text("review.progress", done=done, total=total))
    open_only = st.checkbox(text("review.open_only"), value=True, key="open_only")
    latest = review.decisions(log)
    if done == total:
        st.success(text("review.all_done"))
    for item in state["findings"]:
        if not (open_only and item["id"] in latest):
            decision_card(item, state["doubts"].get(item["id"]), latest.get(item["id"]), user)
    show_log(state, log)


def decision_card(item: dict, doubt: str | None, decision: dict | None, user: User) -> None:
    """One finding with the decision below it."""
    with st.container(border=True):
        finding_text(item, doubt)
        if decision:
            st.info(text("review.decided", action=text(f"review.{decision['action']}"), reviewer=common.safe(decision["reviewer"]),
                         role=text(f"review.roles.{decision['role']}"), after=text(f"evidence.status.{decision['after']}")))
        # The buttons follow the role. The same rule is checked again when the decision is saved.
        if not may(user, "approve"):
            return
        attorney_only = decision and decision["role"] == "attorney"
        if not may(user, "correct") and attorney_only:
            st.caption(text("review.errors.attorney_decided"))
            return
        choices = review.CHOICES if may(user, "correct") else (item["status"],)
        with st.form(f"decide_{item['id']}", border=False):
            now = decision["after"] if decision and may(user, "correct") else item["status"]
            choice = st.radio(text("review.decision"), choices, index=choices.index(now), horizontal=True,
                              format_func=lambda c: text(f"evidence.status.{c}"), key=f"choice_{item['id']}")
            note = st.text_input(text("review.note"), help=text("review.note_help"), max_chars=500, key=f"note_{item['id']}")
            if st.form_submit_button(text("review.save")):
                try:
                    case_service.record_decision(common.repository(), st.session_state.case["id"], item, choice, user, note)
                except ValueError as error:
                    st.error(text(f"review.errors.{error}"))
                else:
                    st.rerun()


def show_log(state: dict, log: list[dict]) -> None:
    """Every step so far, a check that nobody changed it, and the two downloads."""
    st.subheader(text("review.log"))
    if review.log_is_intact(log):
        st.caption(f"{text('review.log_ok')} {text('review.log_' + common.place())}")
    else:
        st.error(text("review.log_broken"))
    # Names and reasons are typed by people, so they are shown as plain words.
    with st.expander(text("review.log_steps", count=len(log)), expanded=common.professional()):
        st.markdown("\n".join(f"{e['number']}. {common.safe(case_service.log_line(e))}" for e in log))
    left, right = st.columns(2)
    left.download_button(text("review.download_file"), case_service.make_case_file(state, log, common.settings().knowledge_dir),
                         "case-file.md", "text/markdown", type="primary")
    right.download_button(text("review.download_log"), json.dumps(log, indent=2, ensure_ascii=False), "review-log.json", "application/json")
