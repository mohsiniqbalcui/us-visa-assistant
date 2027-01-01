"""Assessment: runs the LangGraph workflow and shows the result."""
import hashlib
import json

import streamlit as st

from app.domain import rules
from app.resources import load, text
from app.services.assessment_service import assess
from app.services.bulletin_service import out_of_date, own_line
from app.services.report_service import make_report
from app.ui import common, steps


def fingerprint() -> str:
    """Changes whenever an answer or a document changes, so an old result can be marked as old."""
    session = st.session_state
    documents = [{k: d[k] for k in ("name", "kind", "claims", "quotes")} for d in session.documents]
    return hashlib.sha256(json.dumps([session.profile, documents], sort_keys=True).encode()).hexdigest()


def show() -> None:
    session = st.session_state
    steps.bar("result")
    st.title(text("assessment.title"))
    st.write(text("assessment.intro" if common.professional() else "assessment.intro_simple"))
    missing = rules.missing_answers(session.profile["answers"])
    if missing:
        # Say in one sentence what is missing, with one button that goes to the first open question.
        done = len(rules.REQUIRED) - len(missing)
        steps.locked(text("assessment.locked"), text("assessment.locked_why", done=done, total=len(rules.REQUIRED), open=len(missing)),
                     text("assessment.to_questions" if done else "assessment.to_first"), "questions")
        if common.professional():
            st.caption(text("assessment.missing", names=common.question_names(missing)))
        steps.foot("result", ready=False)
        return
    if st.button(text("assessment.again" if session.result else "assessment.run"), type="primary"):
        run()
        # Draw the page again, so the step bar shows the new check mark.
        st.rerun()
    if session.result:
        if session.result["fingerprint"] != fingerprint():
            st.warning(text("assessment.changed"))
        show_result(session.result)
    steps.foot("result", ready=bool(session.result))


def run() -> None:
    """Run the agents and show each finished step."""
    session, llm = st.session_state, common.allowed_model()
    with st.status(text("assessment.running")) as status:
        state = assess(session.profile, session.documents, common.guidance(), session.resume, llm, common.words(),
                       on_step=lambda step: st.write(text(f"steps.{step}")))
        status.update(label=text("assessment.finished"), state="complete")
    # Only name the model when its words are really in the result.
    session.result = {**state, "fingerprint": fingerprint(), "ai_name": llm.name if llm and state["explanations"] else None}
    repository = common.repository()
    repository.save_assessment(repository.save_profile(session.profile), state)
    session.has_result = True
    common.count("visa", ["eb2_niw"])
    common.count("result", [state["readiness"]])
    common.count("gap", [g["key"] for g in state["result"]["gaps"]])


def show_result(state: dict) -> None:
    result, words = state["result"], common.words()
    if state.get("ai_error"):
        st.warning(text("ai_errors.shown", reason=text(f"ai_errors.{state['ai_error']}")))
    if state["stale_sources"]:
        st.warning(text("assessment.stale", names=", ".join(state["stale_sources"])))
    with st.container(border=True):
        st.subheader(text(f"readiness.{state['readiness']}.title"))
        st.write(text(f"readiness.{state['readiness']}.text"))
        st.write(text("plan.wait", months=state["wait_months"]) if state["wait_months"] else text("plan.no_wait"))

    st.subheader(text("assessment.areas"))
    for area, value in result["areas"].items():
        show_area(area, value, state, words)
    if state["problems"] and common.professional():
        failed = ", ".join(words["areas"][p.split(":")[0]]["name"] for p in state["problems"])
        st.caption(text("assessment.rejected", areas=failed))

    st.subheader(text("assessment.strengths"))
    for claim in result["strengths"]:
        # The EB-2 strength has its own text for each route.
        st.markdown(f"- {words['strengths'][rules.eligibility(st.session_state.profile['answers'])['why'] if claim == 'eb2' else claim]}")
    if not result["strengths"]:
        st.write(text("assessment.no_strengths"))
    elif common.professional():
        st.subheader(text("assessment.evidence"))
        st.dataframe([{text("evidence_table.claim"): words["claims"][r["claim"]]["label"],
                       text("evidence_table.status"): text(f"evidence_status.{r['status']}"),
                       text("evidence_table.files"): ", ".join(r["files"]) or r["passage_file"],
                       text("evidence_table.passage"): r["passage"],
                       text("evidence_table.rule"): r["rule"]} for r in state["evidence"]], hide_index=True, width="stretch")

    for title, items, group in (("attorney", result["flags"], "attorney_flags"),
                                ("contradictions", state["contradictions"], "contradictions")):
        if items:
            st.subheader(text(f"assessment.{title}"))
            for item in items:
                st.markdown(f"- {words[group][item]}")
    if state["questions"] and common.professional():
        st.subheader(text("assessment.questions"))
        for question in state["questions"]:
            st.markdown(f"- {common.safe(question)}")
    visa_line(words)
    st.download_button(text("assessment.download"), make_report(state, words, state["ai_name"]), "eb2-niw-report.md", "text/markdown")


def show_area(area: str, value: dict, state: dict, words: dict) -> None:
    """One required part: its level, the explanation, the sources and the rule behind it."""
    with st.container(border=True):
        name, level = st.columns([3, 1])
        name.markdown(f"**{words['areas'][area]['name']}**  \n{words['areas'][area]['q']}")
        with level:
            common.show_label(value["level"])
            if value["max"] and common.professional():
                st.caption(text("assessment.score", score=value["score"], max=value["max"]))
        # AI text always comes with its sources, so Simple mode shows the short list of gaps instead.
        draft = state["explanations"].get(area) if common.professional() else None
        if draft:
            st.markdown(common.safe(draft["explanation"]))
        else:
            # Without AI text, list the gaps from the rules.
            for gap in [g for g in state["result"]["gaps"] if g["area"] == area]:
                st.markdown(f"- {words['gaps'][gap['key']]['title']}")
        if value["why"] == "notDocumented":
            st.write(text("assessment.not_documented"))
        if not common.professional():
            return
        with st.expander(text("assessment.how")):
            for rule in words["rules"][area]:
                st.markdown(f"**{text('assessment.' + rule['basis'])}.** {rule['text']}")
        wanted = draft["citations"] if draft else [s["id"] for s in state["sources"] if s["area"] == area]
        for source in [s for s in state["sources"] if s["id"] in wanted]:
            common.show_source(source)


def visa_line(words: dict) -> None:
    """The waiting line for the country of birth. It turns into a warning once the month has passed."""
    st.subheader(text("assessment.line"))
    if out_of_date():
        st.warning(text("assessment.line_old", month=load("bulletin")["month"]))
    else:
        st.write(own_line(st.session_state.profile["answers"]["birth"]))
    st.write(words["visa_line"]["all"])
