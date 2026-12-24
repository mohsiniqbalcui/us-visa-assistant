"""Ask about the rules: search the official sources and answer with citations."""
import streamlit as st

from app.agents.question_agent import answer
from app.llm.base import LLMError
from app.rag.faiss_store import DEFAULT_VISA
from app.resources import text
from app.services.checklist_service import all_visas
from app.ui import common


def show() -> None:
    st.title(text("ask.title"))
    st.write(text("ask.intro"))
    # Start with the visa type that was open on the Visa types page.
    visas = all_visas()
    choices = [*visas, None]
    with st.form("ask"):
        visa = st.selectbox(text("ask.visa"), choices, index=choices.index(st.session_state.get("visa", DEFAULT_VISA)),
                            format_func=lambda v: visas[v]["name"] if v else text("ask.every_visa"))
        question = st.text_input(text("ask.question"), placeholder=text("ask.example"), max_chars=500)
        use_resume = st.checkbox(text("ask.use_resume"), disabled=not st.session_state.documents)
        sent = st.form_submit_button(text("ask.send"), type="primary")
    if not (sent and question.strip()):
        return
    session, llm = st.session_state, common.allowed_model()
    with st.spinner(text("ask.searching")):
        try:
            found = answer(question, common.guidance(), session.resume, llm, use_resume, visa)
        except LLMError as error:
            # The search still works when the model does not.
            st.warning(text(f"ai_errors.{error.kind}"))
            found = answer(question, common.guidance(), session.resume, None, use_resume, visa)
    if found["status"] == "answered":
        st.markdown(common.safe(found["answer"]))
    else:
        st.info(text(f"ask.{found['status']}"))
    for source in found["sources"]:
        common.show_source(source)
    if found["resume"]:
        st.subheader(text("ask.resume_passages"))
        for passage in found["resume"]:
            st.markdown("> " + common.safe(" ".join(passage["text"].split())))
            st.caption(common.safe(passage["section"]))
