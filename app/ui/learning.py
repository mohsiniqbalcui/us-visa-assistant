"""Learning: three short pages for new users, about the idea, the problem and how to use the app."""
import streamlit as st

from app.resources import text
from app.ui import common


def idea() -> None:
    """What the app is, what makes it careful, and who it is for."""
    st.title(text("learning.idea.title"))
    st.write(text("learning.idea.intro"))
    cards(text("learning.idea.points"))
    st.subheader(text("learning.idea.who_title"))
    cards(text("learning.idea.who"))
    st.info(text("learning.idea.promise"))
    next_page("learn_problem")


def problem() -> None:
    """Each problem next to what the app does about it."""
    st.title(text("learning.problem.title"))
    st.write(text("learning.problem.intro"))
    for item in text("learning.problem.pairs"):
        with st.container(border=True):
            left, right = st.columns(2)
            for column, side in ((left, "problem"), (right, "answer")):
                column.caption(text(f"learning.problem.{side}"))
                column.markdown(item[side])
    st.subheader(text("learning.problem.limits_title"))
    st.markdown("\n".join(f"- {line}" for line in text("learning.problem.limits")))
    next_page("learn_use")


def use() -> None:
    """The steps for each kind of user, then what the labels mean."""
    st.title(text("learning.use.title"))
    st.write(text("learning.use.intro"))
    # One tab for each kind of user, so nobody reads steps that are not for them.
    for tab, who in zip(st.tabs([text("nav.applicants"), text("nav.reviewers")]), ("applicants", "reviewers")):
        with tab:
            steps(text(f"learning.use.{who}"))
    st.subheader(text("learning.use.labels_title"))
    for label, meaning in ((common.label("strong"), "strong"), (common.label("partial"), "partial"), (common.label("weak"), "weak"),
                           (common.evidence_label("proven"), "proven"), (common.evidence_label("weak"), "weak_claim"),
                           (common.evidence_label("missing"), "missing")):
        st.markdown(f"{label} {text('learning.use.labels.' + meaning)}", unsafe_allow_html=True)
    st.subheader(text("learning.use.data_title"))
    st.write(text(f"learning.use.data_{common.place()}"))
    st.write(text("learning.use.data_ai"))


def cards(items: list[dict]) -> None:
    """Short texts side by side, each with its own heading."""
    for column, item in zip(st.columns(len(items)), items):
        with column.container(border=True):
            st.markdown(f"**{item['title']}**")
            st.write(item["text"])


def steps(items: list[dict]) -> None:
    """Numbered steps, each with a link to the page where it is done."""
    for number, item in enumerate(items, start=1):
        with st.container(border=True):
            st.markdown(f"**{number}. {item['title']}**")
            st.write(item["text"])
            st.page_link(st.session_state.pages[item["page"]], label=text("learning.open", page=text(f"nav.{item['page']}")))


def next_page(page: str) -> None:
    """Lead a new user through the three pages in order."""
    st.page_link(st.session_state.pages[page], label=text("learning.next", page=text(f"nav.{page}")), icon=":material/arrow_forward:")
