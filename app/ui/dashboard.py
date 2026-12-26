"""Overview: where the person stands, what to do next, and how the app is set up."""
import streamlit as st

from app.domain import rules
from app.rag.ingestion import load_sources
from app.resources import text
from app.ui import common


def show() -> None:
    session = st.session_state
    st.title(text("home.title"))
    st.write(text("home.intro"))
    st.page_link(session.pages["learn_use"], label=text("home.new_here"), icon=":material/school:")

    # The latest result first, because it is what people come back for.
    history = common.repository().history()
    state = history[0]["readiness"] if history else "not_assessed"
    with st.container(border=True):
        st.caption(text("home.last_result"))
        st.subheader(text(f"readiness.{state}.title"))
        st.write(text(f"readiness.{state}.text"))
        if history:
            for column, area in zip(st.columns(4), rules.AREAS):
                with column:
                    st.caption(common.words()["areas"][area]["name"])
                    common.show_label(history[0]["levels"][area])

    # The three steps, each with a link to its page.
    st.subheader(text("home.steps"))
    done = len(rules.REQUIRED) - len(rules.missing_answers(session.profile["answers"]))
    files = len(session.documents)
    notes = {"profile": text("home.progress", done=done, total=len(rules.REQUIRED)),
             "documents": text("home.files", count=files) if files else text("home.no_files"),
             "assessment": history[0]["when"].strftime("%d %b %Y") if history else text("home.no_result")}
    for number, (column, (page, note)) in enumerate(zip(st.columns(3), notes.items()), start=1):
        with column.container(border=True, height="stretch"):
            st.markdown(f"**{number}. {text(f'home.step_{page}')}**")
            st.caption(note)
            st.page_link(session.pages[page], label=text("learning.open", page=text(f"nav.{page}")))

    st.subheader(text("home.other"))
    left, right = st.columns(2)
    # People who need another visa type go to the checklists.
    with left.container(border=True, height="stretch"):
        st.markdown(f"**{text('home.other_visas')}**")
        st.write(text("home.other_visas_text"))
        st.page_link(session.pages["visas"], label=text("home.open_visas"))

    # Employers and law firms check a candidate's file instead.
    with right.container(border=True, height="stretch"):
        st.markdown(f"**{text('home.case_review')}**")
        st.write(text("home.case_review_text"))
        st.page_link(session.pages["evidence"], label=text("home.open_case_review"))

    if len(history) > 1:
        with st.expander(text("home.history")):
            st.table([{text("home.history_when"): h["when"].strftime("%d %b %Y"),
                       text("home.history_result"): text(f"readiness.{h['readiness']}.title")} for h in history])
    # How the app is set up matters only to the person who runs it.
    if common.professional():
        setup_status()
    delete_box()


def setup_status() -> None:
    """Say plainly which parts are running, so nobody mistakes a fallback for the real thing."""
    with st.expander(text("home.status"), expanded=common.model() is None or not common.guidance().embedder.by_meaning):
        llm = common.model()
        st.write(text("home.llm_on", name=llm.name) if llm else text("home.llm_off"))
        embedder = common.guidance().embedder
        st.write(text("home.search_on", name=embedder.name) if embedder.by_meaning else text("home.search_off"))
        sources = load_sources(common.settings().knowledge_dir)
        st.write(text("home.sources", count=len(sources), date=min(str(s["accessed"]) for s in sources)))


def delete_box() -> None:
    """Let people remove their data. It needs a tick first, because it cannot be undone."""
    with st.expander(text("home.delete_title")):
        st.write(text(f"home.delete_{common.place()}"))
        sure = st.checkbox(text("home.delete_confirm"))
        if st.button(text("home.delete_button"), disabled=not sure):
            common.repository().delete_everything()
            # Clearing the session also drops the documents, their index and every widget.
            st.session_state.clear()
            st.rerun()
