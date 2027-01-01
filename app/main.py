"""Sets up the page, the shared services and the menu."""
import streamlit as st
from sqlalchemy.exc import InterfaceError, OperationalError

from app.resources import text
from app.services import job_market_service
from app.ui import accuracy, assessment, ask, common, comparison, dashboard, documents, evidence, footer, history, home, job_market, learning, pipeline, plan, profile, red_team, review, start, usage, visas


def main() -> None:
    """Streamlit runs this from top to bottom after every click."""
    st.set_page_config(page_title=text("app.name"), page_icon=":material/fact_check:", layout="wide")
    common.start_session()
    common.page_style()
    common.logo()
    # The story for new visitors and the way in stand alone in the header.
    front = [
        st.Page(home.show, title=text("nav.front"), icon=":material/travel_explore:", url_path="welcome", default=True),
        st.Page(start.show, title=text("nav.start"), icon=":material/explore:", url_path="find-my-visa"),
    ]
    pages = [
        st.Page(dashboard.show, title=text("nav.home"), icon=":material/dashboard:", url_path="overview"),
        st.Page(profile.show, title=text("nav.profile"), icon=":material/person:", url_path="profile"),
        st.Page(documents.show, title=text("nav.documents"), icon=":material/description:", url_path="documents"),
        st.Page(assessment.show, title=text("nav.assessment"), icon=":material/fact_check:", url_path="assessment"),
        st.Page(plan.show, title=text("nav.plan"), icon=":material/event_note:", url_path="plan"),
        st.Page(history.show, title=text("nav.history"), icon=":material/history:", url_path="history"),
        st.Page(visas.show, title=text("nav.visas"), icon=":material/checklist:", url_path="visas"),
        # Without the summary file from Databricks there is nothing to show, so the page stays out of the menu.
        st.Page(job_market.show, title=text("nav.job_market"), icon=":material/work:", url_path="job-market",
                visibility="visible" if job_market_service.read_summary() else "hidden"),
        st.Page(ask.show, title=text("nav.ask"), icon=":material/forum:", url_path="ask"),
    ]
    # The case review for employers and law firms has its own part of the menu.
    case_pages = [
        st.Page(evidence.show, title=text("nav.evidence"), icon=":material/plagiarism:", url_path="evidence"),
        st.Page(comparison.show, title=text("nav.comparison"), icon=":material/balance:", url_path="comparison"),
        st.Page(review.show, title=text("nav.review"), icon=":material/rate_review:", url_path="review"),
    ]
    # The tests and the data of the app itself are for professionals. Simple mode leaves them out of the menu, but their links keep working.
    shown = "visible" if common.professional() else "hidden"
    test_pages = [
        st.Page(accuracy.show, title=text("nav.accuracy"), icon=":material/speed:", url_path="accuracy", visibility=shown),
        st.Page(red_team.show, title=text("nav.red_team"), icon=":material/security:", url_path="red-team", visibility=shown),
        st.Page(pipeline.show, title=text("nav.pipeline"), icon=":material/sync:", url_path="rule-updates", visibility=shown),
        st.Page(usage.show, title=text("nav.usage"), icon=":material/bar_chart:", url_path="usage", visibility=shown),
    ]
    # Three short pages that explain the app to new users.
    learning_pages = [
        st.Page(learning.idea, title=text("nav.learn_idea"), icon=":material/lightbulb:", url_path="idea"),
        st.Page(learning.problem, title=text("nav.learn_problem"), icon=":material/help:", url_path="problem"),
        st.Page(learning.use, title=text("nav.learn_use"), icon=":material/school:", url_path="how-to-use"),
    ]
    # Pages link to each other through this list.
    st.session_state.pages = dict(zip(("home", "profile", "documents", "assessment", "plan", "history", "visas", "job_market", "ask",
                                       "evidence", "comparison", "review", "accuracy", "red_team", "pipeline", "usage",
                                       "learn_idea", "learn_problem", "learn_use", "front", "start"),
                                      pages + case_pages + test_pages + learning_pages + front))
    # The menu is the header bar. On a phone Streamlit folds it into a side menu.
    chosen = st.navigation({"": front, text("nav.applicants"): pages, text("nav.reviewers"): case_pages, text("nav.learning"): learning_pages,
                            text("nav.tests"): test_pages}, position="top")
    # The switch stands above every page. On the opening page it comes after the story, where it does not push it down.
    page, below = st.container(), st.container()
    if chosen == front[0]:
        with below:
            common.top_row()
    else:
        with page:
            common.top_row()
    try:
        with page:
            chosen.run()
    except (OperationalError, InterfaceError):
        # The database of the accounts can be asleep or offline. The message holds no technical details.
        st.error(text("history.database_down"))
    footer.show()
