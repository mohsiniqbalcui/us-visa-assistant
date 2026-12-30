"""Evidence check: every resume claim marked as proven, weak or missing, with the official text beside it."""
import hashlib
import json
import uuid

import streamlit as st

from app.domain.evidence import STATUSES
from app.resources import text
from app.services import accuracy_service, case_service, guardrail_service
from app.ui import common
from app.ui.documents import add_document


def fingerprint() -> str:
    """Changes whenever a document changes, so an old result can be marked as old."""
    files = [[d["name"], d["kind"], d["text"]] for d in st.session_state.documents]
    return hashlib.sha256(json.dumps(files).encode()).hexdigest()


def warn_if_changed() -> None:
    """Say so when the result no longer fits the documents or a file tried a trick. Every screen of the case review uses this."""
    common.show_alerts(st.session_state.case["state"].get("alerts", []))
    if st.session_state.case["fingerprint"] != fingerprint():
        st.warning(text("evidence.changed"))
    was_guarded = st.session_state.case["state"].get("guarded", True)
    if not was_guarded:
        st.error(text("guardrails.result_off"), icon=":material/gpp_bad:")
    if was_guarded != common.guarded():
        st.warning(text("guardrails.changed"))


def show() -> None:
    session = st.session_state
    st.title(text("evidence.title"))
    st.write(text("evidence.intro" if common.professional() else "evidence.intro_simple"))
    has_resume = any(d["kind"] == "resume" for d in session.documents)
    sample_box(open_now=not has_resume)
    guardrails_box()
    if not has_resume:
        st.info(text("evidence.no_resume"))
        st.page_link(session.pages["documents"], label=text("evidence.add_files"))
        return
    st.write(text("evidence.files", count=sum(d["kind"] != "resume" for d in session.documents)))
    st.page_link(session.pages["documents"], label=text("evidence.add_files"))
    if st.button(text("evidence.again" if session.case else "evidence.run"), type="primary", key="run_check"):
        run()
    if session.case:
        warn_if_changed()
        show_result(session.case["state"])


def sample_box(open_now: bool) -> None:
    """Load one of the made-up candidates, so the screens can be tried without private data."""
    session, samples = st.session_state, {p["id"]: p for p in accuracy_service.profiles()}
    with st.expander(text("evidence.sample_title"), expanded=open_now):
        st.caption(text("evidence.sample_text"))
        if session.documents:
            st.caption(text("evidence.sample_replace"))
        chosen = st.selectbox(text("evidence.sample_pick"), list(samples), format_func=lambda i: samples[i]["name"], key="pick_sample")
        if st.button(text("evidence.sample_load"), key="load_sample"):
            clear_documents()
            add_document(text("evidence.sample_resume"), "resume", samples[chosen]["resume"], made_up=True)
            for document in samples[chosen]["documents"]:
                add_document(document["name"], document["kind"], document["text"], made_up=True)
            st.rerun()


def clear_documents() -> None:
    """Close the open files. A new candidate also starts a new case with its own log."""
    session = st.session_state
    for document in session.documents:
        session.resume.remove(document["name"])
    session.documents, session.case = [], None


def guardrails_box() -> None:
    """The switch for the guardrails. It only moves while every open file is made up."""
    session = st.session_state
    allowed = case_service.may_switch_off(session.documents)
    if not allowed:
        # A real file always turns the guardrails on again.
        session.guardrails = session.guardrails_switch = True
    elif "guardrails_switch" not in session:
        # Streamlit forgets a widget when its page closes, so the choice is kept under its own name too.
        session.guardrails_switch = session.get("guardrails", True)
    with st.container(border=True):
        session.guardrails = st.toggle(f"**{text('guardrails.label')}**", key="guardrails_switch", disabled=not allowed)
        if session.guardrails:
            st.caption(text("guardrails.is_on" if allowed else "guardrails.locked"))
        else:
            st.error(text("guardrails.is_off"), icon=":material/gpp_bad:")
        if st.button(text("guardrails.load_demo"), key="load_trick_demo", help=text("guardrails.load_demo_help")):
            clear_documents()
            for document in guardrail_service.demo_documents():
                add_document(document["name"], document["kind"], document["text"], document["hidden"], raw=document["raw"], made_up=True)
            st.rerun()
        if allowed:
            with st.expander(text("guardrails.impact"), expanded=not session.guardrails):
                show_impact()


@st.cache_data(max_entries=50)
def impact(documents: list[dict]) -> dict:
    """The same made-up files give the same numbers, so one run is enough."""
    return guardrail_service.impact(documents)


def show_impact() -> None:
    """What the same files lead to with and without the guardrails."""
    # Only made-up files get here, so nothing private stays in the cache.
    found = impact(st.session_state.documents)
    st.table([{text("guardrails.what"): text(f"guardrails.measures.{name}"), text("guardrails.with"): str(found["on"][name]),
               text("guardrails.without"): str(found["off"][name])} for name in found["on"]])
    st.caption(text("guardrails.impact_help"))


def run() -> None:
    """Run the agents, show each finished step and write the run into the log."""
    session = st.session_state
    with st.status(text("evidence.running")) as status:
        guarded = common.guarded()
        state = case_service.check_case(session.documents, common.allowed_model(guarded), guarded=guarded,
                                        on_step=lambda step: st.write(text(f"evidence.steps.{step}")))
        status.update(label=text("evidence.finished"), state="complete")
    # A repeated check stays in the same case, so earlier decisions on unchanged findings remain.
    case_id = session.case["id"] if session.case else uuid.uuid4().hex
    session.case = {"id": case_id, "state": state, "fingerprint": fingerprint()}
    case_service.record_check(common.repository(), case_id, state)
    # The made-up candidates would drown the real numbers, so they are not counted.
    if not any(d.get("made_up") for d in session.documents):
        common.count("missing", [f["criterion"] for f in state["findings"] if f["status"] == "missing"])


def show_result(state: dict) -> None:
    """The counts, the findings and the documents that support nothing."""
    if state["ai_error"]:
        st.warning(text("ai_errors.shown", reason=text(f"ai_errors.{state['ai_error']}")))
    if common.professional():
        st.caption(text("evidence.ai_on" if state["ai_checked"] else "evidence.ai_off"))
        if state["dropped"]:
            st.caption(text("evidence.dropped", count=state["dropped"]))
    findings = state["findings"]
    if not findings:
        st.info(text("evidence.nothing"))
        return
    for column, status in zip(st.columns(3), STATUSES):
        column.metric(text(f"evidence.status.{status}"), sum(f["status"] == status for f in findings), border=True)
    st.caption(text("evidence.status_help"))
    if not state["name"]:
        st.warning(text("evidence.no_name"))
    if state["unused"]:
        st.info(text("evidence.unused", names=common.safe(", ".join(state["unused"]))))
    wanted = st.segmented_control(text("evidence.show"), ["all", *STATUSES], default="all", required=True, key="show_status",
                                  format_func=lambda s: text("evidence.everything" if s == "all" else f"evidence.status.{s}"))
    for item in findings:
        if wanted in ("all", item["status"]):
            finding_card(item, state["doubts"].get(item["id"]))
    common.next_step("comparison")


def finding_card(item: dict, doubt: str | None) -> None:
    """One claim on the left and the official text for it on the right."""
    with st.container(border=True):
        finding_text(item, doubt)


def finding_text(item: dict, doubt: str | None) -> None:
    """What the claim says, what the document says, and what the rule asks for. The Reviewer screen uses this too."""
    words = case_service.criteria()[item["criterion"]]
    st.markdown(f"**{words['label']}** {common.evidence_label(item['status'])}", unsafe_allow_html=True)
    # Simple mode puts the official text one click away, below the finding.
    left, right = st.columns(2) if common.professional() else (st.container(), None)
    with left:
        # A point that comes from a document would only repeat its own sentence.
        quote = "> " + common.safe(item["passage"]) if item["file"] and item["found_by"] != "document" else ""
        origin = {"rules": "claim", "document": "claim_document", "ai": "claim_ai"}[item["found_by"]]
        st.caption(text(f"evidence.{origin}"))
        st.markdown(common.safe(item["text"]))
        st.markdown(f"**{text('evidence.reasons.' + item['reason'])}**")
        if item["file"]:
            st.caption(f"{text('evidence.document')}: {common.safe(item['file'])}")
            if quote and right is not None:
                st.markdown(quote)
        if doubt:
            st.warning(text("evidence.doubt", reason=common.safe(doubt)))
        if item["status"] != "proven" and right is None:
            st.markdown(f"**{text('evidence.ask')}:** {words['ask']}")
    with right or st.expander(text("evidence.proof_simple" if quote else "evidence.rule_simple")):
        if quote and right is None:
            st.markdown(quote)
        sources = list(case_service.sources_for(item["criterion"], common.settings().knowledge_dir).items())
        show_rule(*sources[0])
        if item["status"] != "proven" and right is not None:
            st.markdown(f"**{text('evidence.ask')}:** {words['ask']}")
        if len(sources) > 1 and right is not None:
            with st.expander(text("evidence.more_rules")):
                for source in sources[1:]:
                    show_rule(*source)


def show_rule(visa: str, source: dict) -> None:
    """The official words for one visa, with a link to the page they come from."""
    st.caption(f"{text('evidence.rule')}, {case_service.paths()[visa]['short']}: [{source['title']}]({source['url']}). {common.last_checked(source['accessed'])}")
    st.markdown(common.safe(source["text"]))
