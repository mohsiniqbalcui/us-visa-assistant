"""Your profile: the guided questions, one topic at a time. Every answer is saved as soon as it changes."""
import streamlit as st

from app.domain import journey, rules
from app.resources import text
from app.ui import common, steps


def show() -> None:
    session = st.session_state
    profile, words = session.profile, common.words()
    # The bar is filled at the end, because an answer on this page can finish a topic or the whole step.
    top = st.container()
    st.title(text("profile.title"))
    st.write(f"{text('profile.intro')} {text('profile.' + common.place())}")
    before = repr(profile)
    # Without a choice, start with the first topic that has an open question.
    if "topic" not in session:
        session.topic = next((t["topic"] for t in topics(profile) if t["open"]), 0)
    topic_bar, number = st.container(), session.topic
    st.subheader(words["steps"][number]["title"])
    # The free-text description belongs to the topic about the planned work.
    if number == 1:
        planned_work(profile)
    for question in words["questions"]:
        if question["step"] == number:
            ask(question, profile["answers"])
    if repr(profile) != before:
        common.repository().save_profile(profile)
    with topic_bar:
        topic_buttons(topics(profile), number)
    with top:
        steps.bar("questions")
    way_on(topics(profile), number)


def topics(profile: dict) -> list[dict]:
    """The four topics with their open questions."""
    words = common.words()
    return journey.topics(words["questions"], len(words["steps"]), rules.missing_answers(profile["answers"]))


def open_topic(number: int) -> None:
    """Show another topic from its top."""
    st.session_state.topic = number
    st.session_state.scroll_up = st.session_state.get("scroll_up", 0) + 1
    st.rerun()


def topic_buttons(found: list[dict], here: int) -> None:
    """One button for each topic, with a check mark when its required answers are there."""
    names = [step["name"] for step in common.words()["steps"]]
    with st.container(horizontal=True, key="topics"):
        for topic, name in zip(found, names):
            n = topic["topic"]
            icon = f":material/counter_{n + 1}:" if topic["open"] else ":material/check_circle:"
            if st.button(name, icon=icon, type="primary" if n == here else "secondary", key=f"topic_{n}"):
                open_topic(n)
    left = len(found[here]["open"])
    st.caption(text("profile.topic_done") if not left else text("profile.count_one") if left == 1 else text("profile.count", open=left))


def way_on(found: list[dict], here: int) -> None:
    """Lead through the topics. After the last one, name what is open, or go on to the next step."""
    names = [step["name"] for step in common.words()["steps"]]
    unfinished = [t for t in found if t["open"]]
    last = here == len(found) - 1
    if last and unfinished:
        st.warning(text("profile.left", names=", ".join(f"{names[t['topic']]} ({len(t['open'])})" for t in unfinished)))
    elif not unfinished:
        st.success(text("profile.complete"), icon=":material/check_circle:")
    if not last or unfinished:
        with st.container(horizontal=True, horizontal_alignment="distribute", key="topic_foot"):
            if here and st.button(text("profile.before", name=names[here - 1]), icon=":material/arrow_back:", key="topic_back"):
                open_topic(here - 1)
            if not last:
                if st.button(text("profile.after", name=names[here + 1]), type="primary", icon=":material/arrow_forward:", icon_position="right", key="topic_on"):
                    open_topic(here + 1)
            elif unfinished[0]["topic"] != here and st.button(text("profile.left_go"), type="primary", key="topic_open"):
                open_topic(unfinished[0]["topic"])
    if not unfinished:
        steps.foot("questions")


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
    with st.container(border=True, key=f"q_{name}"):
        # The mark is drawn after the answer is read, so it changes with the same click.
        title = st.empty()
        if question["many"]:
            st.caption(" ".join(filter(None, [question["help"], text("profile.many")])))
            answers[name] = [value for value, words in labels.items()
                             if st.checkbox(words, value=value in (answers.get(name) or []), key=f"w_{name}_{value}")]
        else:
            values = list(labels)
            current = values.index(answers[name]) if answers.get(name) in values else None
            choice = st.radio(question["text"], values, index=current, format_func=labels.get, key=f"w_{name}", label_visibility="collapsed")
            if question["help"]:
                st.caption(question["help"])
            if choice:
                answers[name] = choice
        mark = ":green[:material/check_circle:]" if answers.get(name) else ":material/radio_button_unchecked:"
        extra = f" :gray[({text('profile.optional')})]" if name not in rules.REQUIRED else ""
        title.markdown(f"{mark} **{question['text']}**{extra}")
