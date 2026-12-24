"""Ask about the rules: search the official sources and answer with citations."""
import streamlit as st

from app.agents.question_agent import answer
from app.llm.base import LLMError
from app.resources import text
from app.ui import common


def show() -> None:
    st.title(text("ask.title"))
    st.write(text("ask.intro"))
    with st.form("ask"):
        question = st.text_input(text("ask.question"), placeholder=text("ask.example"), max_chars=500)
        use_resume = st.checkbox(text("ask.use_resume"), disabled=not st.session_state.documents)
        sent = st.form_submit_button(text("ask.send"), type="primary")
    if not (sent and question.strip()):
        return
    session, llm = st.session_state, common.allowed_model()
    with st.spinner(text("ask.searching")):
        try:
            found = answer(question, common.guidance(), session.resume, llm, use_resume)
        except LLMError as error:
            # The search still works when the model does not.
            st.warning(text(f"ai_errors.{error.kind}"))
            found = answer(question, common.guidance(), session.resume, None, use_resume)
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
