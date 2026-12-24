"""Sets up the page, the shared services and the menu."""
import streamlit as st

from app.resources import text
from app.ui import assessment, ask, common, dashboard, documents, plan, profile, visas


def main() -> None:
    """Streamlit runs this from top to bottom after every click."""
    st.set_page_config(page_title=text("app.name"), page_icon=":material/fact_check:", layout="wide")
    common.start_session()
    pages = [
        st.Page(dashboard.show, title=text("nav.home"), icon=":material/home:", url_path="home", default=True),
        st.Page(profile.show, title=text("nav.profile"), icon=":material/person:", url_path="profile"),
        st.Page(documents.show, title=text("nav.documents"), icon=":material/description:", url_path="documents"),
        st.Page(assessment.show, title=text("nav.assessment"), icon=":material/fact_check:", url_path="assessment"),
        st.Page(plan.show, title=text("nav.plan"), icon=":material/event_note:", url_path="plan"),
        st.Page(visas.show, title=text("nav.visas"), icon=":material/checklist:", url_path="visas"),
        st.Page(ask.show, title=text("nav.ask"), icon=":material/forum:", url_path="ask"),
    ]
    # Pages link to each other through this list.
    st.session_state.pages = dict(zip(("home", "profile", "documents", "assessment", "plan", "visas", "ask"), pages))
    chosen = st.navigation(pages)
    common.consent_box()
    chosen.run()
    st.divider()
    st.caption(text("app.disclaimer"))
