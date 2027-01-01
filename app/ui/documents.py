"""Your documents: upload, embed and compare a resume, and link proof to claims."""
import re

import streamlit as st

from app.agents.document_agent import read_document
from app.domain.guard import for_ai
from app.llm.base import LLMError
from app.rag.retrieval import compare
from app.resources import text
from app.services.cv_parser import PICTURES, DocumentError
from app.services.document_service import make_document, read_upload, sort_document, twin
from app.ui import common, steps

# How much of a document the preview shows.
PREVIEW = 3000
# Where a file can belong, and how many files one upload may have.
KINDS = ("resume", "proof", "own")
MAX_FILES = 10


def show() -> None:
    session = st.session_state
    # The bar is filled at the end, so a file that is added now gets its check mark at once.
    top = st.container()
    st.title(text("documents.title"))
    st.write(text("documents.intro" if common.professional() else "documents.intro_simple"))
    st.caption(text("documents.privacy" if common.professional() else "documents.privacy_simple"))
    upload_form()
    if not session.documents:
        st.info(text("documents.none"))
    for document in list(session.documents):
        document_card(document)
    # The matches by meaning never change a result, so Simple mode leaves them out.
    if common.professional() and session.documents:
        comparison()
    with top:
        steps.bar("proof")
    steps.foot("proof")


def upload_form() -> None:
    """Add one or more files. Each text is split, embedded and put into the FAISS index in memory."""
    with st.form("upload", clear_on_submit=True):
        kind = st.radio(text("documents.kind"), ["auto", *KINDS], format_func=lambda k: text(f"documents.kind_{k}"), horizontal=True)
        files = st.file_uploader(text("documents.upload"), type=["pdf", "docx", "txt", *PICTURES], accept_multiple_files=True)
        sent = st.form_submit_button(text("documents.add"), type="primary")
    if not (sent and files):
        return
    if len(files) > MAX_FILES:
        st.warning(text("documents.too_many", count=MAX_FILES))
    # Files that look like a resume go first, because its name helps to sort the others.
    for file in sorted(files[:MAX_FILES], key=lambda f: not re.search(r"resume|\bcv\b|curriculum", re.sub(r"[_.-]+", " ", f.name), flags=re.I)):
        with st.spinner(text("documents.opening", name=common.safe(file.name))):
            add_upload(file.name, file.getvalue(), kind)


def add_upload(name: str, data: bytes, kind: str) -> bool:
    """Read one file, skip it when it is here already, sort it and add it. Each result is said on screen. True when it was added."""
    shown = common.safe(name)
    try:
        # Text that a person cannot see is left out here, before the rules or the AI read anything.
        # Contact details are of no use for the comparison, so they are dropped as well.
        content, alerts = read_upload(name, data)
    except DocumentError as error:
        st.error(f"{shown}: {text(f'document_errors.{error.kind}')}")
        return False
    alike, other = twin(name, content, st.session_state.documents)
    if alike == "same":
        # The same proof twice would look like more evidence than there is.
        st.warning(text("documents.same", name=shown, other=common.safe(other)))
        return False
    found, part = sort_document(name, content, common.candidate_names())
    count = add_document(name, part if kind == "auto" else kind, content, alerts, type=found)
    done = text("documents.added", name=shown)
    if kind == "auto":
        done += " " + (text("documents.sorted", type=text(f"documents.types.{found}")) if found != "other" else text("documents.not_sorted"))
    st.success(f"{done} {text('documents.passages', count=count)}" if common.professional() else done)
    if alike == "nearly":
        st.warning(text("documents.nearly", name=shown, other=common.safe(other)))
    return True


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
        facts = [text(f"documents.types.{document['type']}")] if document.get("type", "other") != "other" else []
        if common.professional():
            facts.append(text("documents.passages", count=document["passages"]))
        if facts:
            st.caption(". ".join(facts))
        # The app can sort a file wrongly, so the person always has the last word.
        document["kind"] = st.selectbox(text("documents.belongs"), KINDS, index=KINDS.index(document["kind"]),
                                        format_func=lambda k: text(f"documents.kind_{k}"), key=f"kind_{name}")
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
            steps.file_removed()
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
