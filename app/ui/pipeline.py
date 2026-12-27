"""Rule updates: each step of the pipeline, when it last ran, and what passed or failed."""
from datetime import datetime

import streamlit as st

from app.resources import color, load, text
from app.services import status_service
from app.services.pipeline_service import STEPS, attention_line, in_words
from app.ui import common


@st.cache_data(ttl=600, show_spinner=False)
def status(url: str) -> dict | None:
    """The last report. It changes once a day, so ten minutes in the cache are fine."""
    return status_service.read_status(url)


def show() -> None:
    st.title(text("pipeline.title"))
    st.write(text("pipeline.intro"))
    report = status(common.settings().status_url)
    if report:
        last_run(report)
    else:
        st.info(text("pipeline.no_status"))
    live_rules()
    try_it()
    if report:
        sources(report)
        history(report)


def state_label(state: str) -> str:
    """The label for one step or one check. An unknown word from the status file counts as skipped."""
    state = state if state in ("passed", "look", "failed") else "skipped"
    return common.badge(text(f"pipeline.states.{state}"), color(f"pipeline.{state}"), color(f"on_pipeline.{state}"))


def when(value: str) -> str:
    """A time from the report, in UTC, because the page does not know where the reader is."""
    try:
        return datetime.fromisoformat(str(value)).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return "-"


def last_run(report: dict) -> None:
    """The four steps side by side, then what a person has to do."""
    st.subheader(text("pipeline.last_run"))
    done = {s.get("step"): s for s in report["steps"]}
    for number, (column, name) in enumerate(zip(st.columns(len(STEPS)), STEPS), start=1):
        step = done.get(name, {})
        with column.container(border=True, height="stretch"):
            st.markdown(f"**{number}. {text(f'pipeline.steps.{name}')}**")
            st.markdown(state_label(step.get("state", "skipped")), unsafe_allow_html=True)
            st.caption(when(step.get("at", "")))
            # Show only the numbers this version of the app has words for.
            words = text("pipeline.numbers")
            for key, value in (step.get("numbers") or {}).items():
                if key in words:
                    st.caption(f"{words[key]}: {int(value)}")
    # The last step always belongs to a person.
    request = str(report.get("request") or "")
    if request.startswith("https://github.com/"):
        st.warning(text("pipeline.waiting"), icon=":material/approval:")
        st.link_button(text("pipeline.open_request"), request)
    else:
        st.success(text("pipeline.nothing_waiting"), icon=":material/check_circle:")
    if report["attention"]:
        st.markdown(f"**{text('pipeline.attention')}**")
        for item in report["attention"]:
            st.markdown("- " + common.safe(needs(item)))


def needs(item: dict) -> str:
    """One open point in words. A report from a newer version may have a kind that this version does not know."""
    try:
        return attention_line(item)
    except (KeyError, TypeError):
        return text("pipeline.needs_other")


def live_rules() -> None:
    """The quality checks on the rules of this app, run right now."""
    st.subheader(text("pipeline.live"))
    bulletin = load("bulletin")
    st.write(text("pipeline.live_text", month=bulletin["month"]))
    check_list(status_service.live_checks(common.settings().knowledge_dir))


def check_list(report: list[dict]) -> None:
    """One line for each check, with what it found."""
    with st.container(border=True):
        for line in report:
            st.markdown(f"{state_label(line['state'])} {text('pipeline.checks.' + line['check'])}", unsafe_allow_html=True)
            if line["found"]:
                st.caption(common.safe("; ".join(map(in_words, line["found"][:8]))))


def try_it() -> None:
    """Paste a bulletin, or load an example, and see what the checks say. Nothing is saved."""
    session = st.session_state
    st.subheader(text("pipeline.try"))
    st.write(text("pipeline.try_text"))
    buttons = st.container(horizontal=True)
    # The examples are written before the text box is drawn, because Streamlit does not allow it afterwards.
    if buttons.button(text("pipeline.try_good"), key="bulletin_good"):
        session.bulletin_text = status_service.example(broken=False)
    if buttons.button(text("pipeline.try_bad"), key="bulletin_bad"):
        session.bulletin_text = status_service.example(broken=True)
    pasted = st.text_area(text("pipeline.try_box"), key="bulletin_text", height=140, max_chars=60000)
    if not pasted.strip():
        return
    found = status_service.try_bulletin(pasted)
    if "error" in found:
        st.error(text(f"pipeline.bulletin_errors.{found['error']}"))
        return
    if found["passed"]:
        st.success(text("pipeline.try_passed", month=found["month"]))
    else:
        st.error(text("pipeline.try_failed", month=found["month"]))
    names = load("pipeline")
    if found["changes"]:
        st.table([{text("pipeline.table.line"): f"{names['lines'][c['line']]}, {names['charts'][c['chart']]}",
                   text("pipeline.table.country"): names["countries"][c["country"]],
                   text("pipeline.table.before"): c["before"], text("pipeline.table.after"): c["after"]} for c in found["changes"]])
    else:
        st.write(text("pipeline.try_same"))
    check_list(found["quality"])


def sources(report: dict) -> None:
    """Every official source with the result of the last comparison."""
    words = text("pipeline.source_states")
    with st.expander(text("pipeline.sources", count=len(report["sources"]))):
        st.dataframe([{text("pipeline.table.source"): str(s.get("title", "")), text("pipeline.table.result"): words.get(s.get("state"), words["unread"]),
                       text("pipeline.table.official"): str(s.get("official") or "-")} for s in report["sources"]], hide_index=True, width="stretch")


def history(report: dict) -> None:
    """The earlier runs, newest first."""
    with st.expander(text("pipeline.history")):
        st.dataframe([{text("pipeline.table.when"): when(h.get("started", "")),
                       text("pipeline.table.passed"): f"{sum(s != 'failed' and s != 'skipped' for s in h.get('states', []))}/{len(STEPS)}",
                       text("pipeline.table.files"): h.get("files", 0), text("pipeline.table.attention"): h.get("attention", 0)}
                      for h in report["history"]], hide_index=True, width="stretch")
