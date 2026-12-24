"""Your profile: the guided questions. Every answer is saved as soon as it changes."""
import streamlit as st

from app.domain import rules
from app.resources import text
from app.ui import common


def show() -> None:
    st.title(text("profile.title"))
    st.write(f"{text('profile.intro')} {text('profile.' + common.place())}")
    profile, words = st.session_state.profile, common.words()
    before = repr(profile)
    for number, tab in enumerate(st.tabs([step["name"] for step in words["steps"]])):
        with tab:
            st.subheader(words["steps"][number]["title"])
            # The free-text description belongs to the step about the planned work.
            if number == 1:
                planned_work(profile)
            for question in words["questions"]:
                if question["step"] == number:
                    ask(question, profile["answers"])
    if repr(profile) != before:
        common.repository().save_profile(profile)

    open_questions = rules.missing_answers(profile["answers"])
    if open_questions:
        st.info(text("profile.left", count=len(open_questions), names=common.question_names(open_questions)))
    else:
        st.success(text("profile.complete"))
        st.page_link(st.session_state.pages["documents"])
        st.page_link(st.session_state.pages["assessment"])


def planned_work(profile: dict) -> None:
    """The occupation and the proposed endeavor in the person's own words."""
    profile["occupation"] = st.text_input(text("profile.occupation"), value=profile["occupation"], max_chars=200,
                                          placeholder=text("profile.occupation_example"), key="w_occupation")
    profile["endeavor"] = st.text_area(text("profile.endeavor"), value=profile["endeavor"], max_chars=3000, height=160,
                                       help=text("profile.endeavor_help"), key="w_endeavor")


def ask(question: dict, answers: dict) -> None:
    """Draw one question and store its answer."""
    name = question["id"]
    # The exceptional ability list is only needed when the degree route is not clear.
    if question["when"] == "needs_exceptional" and not rules.needs_exceptional(answers):
        answers.pop(name, None)
        return
    labels = {o["value"]: o["label"] for o in question["options"]}
    if question["many"]:
        st.markdown(f"**{question['text']}**")
        st.caption(" ".join(filter(None, [question["help"], text("profile.many")])))
        picked = [value for value, words in labels.items()
                  if st.checkbox(words, value=value in (answers.get(name) or []), key=f"w_{name}_{value}")]
        answers[name] = picked
    else:
        values = list(labels)
        current = values.index(answers[name]) if answers.get(name) in values else None
        choice = st.radio(question["text"], values, index=current, format_func=labels.get, key=f"w_{name}")
        if question["help"]:
            st.caption(question["help"])
        if choice:
            answers[name] = choice
