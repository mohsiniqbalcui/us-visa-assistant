"""Plan: the dated steps, and a screen to try out improvements."""
import streamlit as st

from app.domain import roadmap, rules
from app.resources import text
from app.services.evidence_service import documented_claims
from app.services.report_service import step_text
from app.ui import common, steps


def show() -> None:
    session, words = st.session_state, common.words()
    if session.result:
        steps.note("reached", "plan")
    steps.bar("plan")
    st.title(text("plan.title"))
    if not session.result:
        # The files are gone after a visit, so a returning person has to run the result again.
        why = "run_again" if session.has_result else "first_run"
        # With open questions the result page would only send people on, so go there directly.
        if rules.missing_answers(session.profile["answers"]):
            steps.locked(text("plan.locked"), text("plan.questions_first"), text("assessment.to_questions"), "questions")
        else:
            steps.locked(text("plan.locked"), text(f"plan.{why}"), text("plan.to_result"), "result")
        steps.foot("plan")
        return
    state = session.result
    st.write(text("plan.intro"))
    st.subheader(text("plan.wait", months=state["wait_months"]) if state["wait_months"] else text("plan.no_wait"))
    st.caption(text("plan.guess"))
    # One block for each period that has something to do.
    for month in roadmap.MILESTONES:
        todo = [s for s in state["plan"] if s["month"] == month]
        if not todo:
            continue
        with st.container(border=True):
            st.markdown(f"**{text('plan.month', months=month)}**")
            for number, step in enumerate(todo):
                title, action = step_text(step, words)
                # The tick is only a reminder for this visit. It does not change the result.
                st.checkbox(f"**{title}** {action}", key=f"done_{month}_{number}_{step['key']}")
    if not state["plan"]:
        st.write(text("plan.empty"))
    if common.professional():
        what_if(words)
    steps.foot("plan")


def what_if(words: dict) -> None:
    """Run the same rules on improved answers and show both results side by side."""
    answers = st.session_state.profile["answers"]
    documented = documented_claims(st.session_state.documents)
    today = rules.evaluate(answers, documented)
    open_claims = sorted({g["claim"] for g in today["gaps"]} | set(today["undocumented"]), key=list(words["claims"]).index)
    st.subheader(text("plan.what_if"))
    st.write(text("plan.what_if_help"))
    closed = st.multiselect(text("plan.what_if_pick"), open_claims, format_func=lambda c: words["claims"][c]["label"])
    later = roadmap.simulate(answers, documented, closed)
    for column, title, result in zip(st.columns(2), ("plan.now", "plan.then"), (today, later)):
        with column.container(border=True):
            st.caption(text(title))
            st.markdown(f"**{text('readiness.' + result['readiness'] + '.title')}**")
            for area, value in result["areas"].items():
                st.markdown(f"{words['areas'][area]['name']} {common.label(value['level'])}", unsafe_allow_html=True)
