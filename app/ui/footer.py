"""The bottom bar of every page: where to go, what the app is not, and when its facts were checked."""
import streamlit as st

from app.resources import text
from app.services.path_service import facts
from app.ui import common

# The links of each column, by the names in session_state.pages.
COLUMNS = {"people": ("start", "profile", "visas", "history"), "learn": ("learn_problem", "learn_use", "ask"),
           "firms": ("evidence", "comparison", "review")}


def show() -> None:
    with st.container(key="footer"):
        about, *columns = st.columns([2, 1, 1, 1], gap="large")
        about.markdown(f"**{text('app.name')}**")
        about.markdown(text("footer.about"))
        for column, (name, pages) in zip(columns, COLUMNS.items()):
            with column:
                st.markdown(f"**{text(f'footer.{name}')}**")
                for page in pages:
                    st.page_link(st.session_state.pages[page], label=text(f"nav.{page}"))
        st.divider()
        st.markdown(text("app.disclaimer"))
        st.markdown(text("footer.checked", date=common.day(facts()["checked"])))
