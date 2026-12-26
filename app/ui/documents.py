"""Your documents: upload, embed and compare a resume, and link proof to claims."""
import streamlit as st

from app.agents.document_agent import read_document
from app.domain.guard import for_ai
from app.llm.base import LLMError
from app.rag.retrieval import compare
from app.resources import text
from app.services.cv_parser import DocumentError
from app.services.document_service import make_document, read_upload
from app.ui import common

# How much of a document the preview shows.
PREVIEW = 3000


def show() -> None:
    session = st.session_state
    st.title(text("documents.title"))
    st.write(text("documents.intro" if common.professional() else "documents.intro_simple"))
    st.caption(text("documents.privacy" if common.professional() else "documents.privacy_simple"))
    upload_form()
    if not session.documents:
        st.info(text("documents.none"))
        return
    for document in list(session.documents):
        document_card(document)
    # The matches by meaning never change a result, so Simple mode leaves them out.
    if common.professional():
        comparison()
    common.next_step("assessment")


def upload_form() -> None:
    """Add one file. Its text is split, embedded and put into the FAISS index in memory."""
    with st.form("upload", clear_on_submit=True):
        kind = st.radio(text("documents.kind"), ["resume", "proof", "own"], format_func=lambda k: text(f"documents.kind_{k}"), horizontal=True)
        file = st.file_uploader(text("documents.upload"), type=["pdf", "docx", "txt"])
        sent = st.form_submit_button(text("documents.add"), type="primary")
    if not (sent and file):
        return
    try:
        # Text that a person cannot see is left out here, before the rules or the AI read anything.
        # Contact details are of no use for the comparison, so they are dropped as well.
        content, alerts = read_upload(file.name, file.getvalue())
    except DocumentError as error:
        st.error(text(f"document_errors.{error.kind}"))
        return
    count = add_document(file.name, kind, content, alerts)
    done = text("documents.added", name=common.safe(file.name))
    st.success(f"{done} {text('documents.passages', count=count)}" if common.professional() else done)


def add_document(name: str, kind: str, content: str, hidden: list[dict] | None = None, **more) -> int:
    """Put one text into this visit's documents and index. The sample candidates use this too, with made_up=True in more."""
    session = st.session_state
    count = session.resume.add(name, content)
    # A file with the same name replaces the earlier one.
    session.documents = [d for d in session.documents if d["name"] != name]
    session.documents.append({**make_document(name, kind, content, hidden), "passages": count, **more})
    return count


def document_card(document: dict) -> None:
    """One document: what it is, what the AI found, and what the person says it proves."""
    session, claims, name = st.session_state, common.words()["claims"], document["name"]
    with st.container(border=True):
        st.markdown(f"**{common.safe(name)}**")
        kind = text(f"documents.kind_{document['kind']}")
        st.caption(f"{kind}. {text('documents.passages', count=document['passages'])}" if common.professional() else kind)
        common.show_alerts([{**a, "file": name} for a in document.get("alerts", [])])
        if document["kind"] == "proof":
            document["claims"] = st.multiselect(text("documents.supports"), list(claims), default=document["claims"],
                                                format_func=lambda c: claims[c]["label"], help=text("documents.supports_help"), key=f"claims_{name}")
        else:
            st.caption(text(f"documents.{document['kind']}_note"))
        buttons = st.container(horizontal=True)
        if common.allowed_model() and buttons.button(text("documents.read_ai"), key=f"read_{name}"):
            read_with_ai(document)
        if buttons.button(text("documents.remove"), key=f"remove_{name}"):
            session.resume.remove(name)
            session.documents = [d for d in session.documents if d["name"] != name]
            st.rerun()
        for fact in document["quotes"]:
            st.markdown(f"**{claims[fact['claim']]['label']}.** {common.safe(fact['statement'])}")
            st.markdown("> " + common.safe(" ".join(fact["quote"].split())))
        # Everybody can check what the AI would get, as soon as there is an AI.
        if common.professional() or common.model():
            ai_view(document)


def ai_view(document: dict) -> None:
    """Show the text exactly as the AI would get it, so the person can check what is hidden before they agree."""
    with st.expander(text("privacy.title")):
        hider = common.hider()
        shown = hider.hide(for_ai(document["text"]))
        counts = ", ".join(f"{text('privacy.kinds.' + kind)} ({number})" for kind, number in hider.counts().items())
        st.write(text("privacy.hidden", kinds=counts) if counts else text("privacy.nothing"))
        st.caption(text("privacy.limits"))
        # A plain text box, so nothing in the document can turn into a link or a picture.
        st.code(shown[:PREVIEW], language=None, wrap_lines=True)


def read_with_ai(document: dict) -> None:
    """Let the document agent pull out facts. Every quote is checked against the file."""
    try:
        with st.spinner(text("documents.reading")):
            facts = read_document(common.allowed_model(), document["text"], common.words()["claims"])
    except LLMError as error:
        st.error(text(f"ai_errors.{error.kind}"))
        return
    document.update(quotes=facts["quotes"], degree=facts["degree"])
    st.write(text("documents.read_done", count=len(facts["quotes"])) if facts["quotes"] else text("documents.read_empty"))
    if facts["dropped"]:
        st.caption(text("documents.read_dropped", count=facts["dropped"]))
    if facts["cut"]:
        st.caption(text("documents.read_cut"))


def comparison() -> None:
    """The closest passages for every point, next to the guidance they relate to."""
    claims = common.words()["claims"]
    st.subheader(text("documents.matches"))
    st.caption(text("documents.matches_help"))
    for claim, match in compare(st.session_state.resume, common.guidance(), claims).items():
        count = len(match["passages"])
        with st.expander(f"{claims[claim]['label']} ({count})"):
            for passage in match["passages"]:
                st.markdown("> " + common.safe(" ".join(passage["text"].split())))
                st.caption(f"{common.safe(passage['file'])}. {text('documents.similarity', score=format(passage['score'], '.2f'))}")
            if not count:
                st.write(text("documents.no_match"))
            rule = match["guidance"]
            st.markdown(f"**{text('documents.related_rule')}:** [{rule['source']['short_title']}, {rule['section']}]({rule['source']['url']})")
