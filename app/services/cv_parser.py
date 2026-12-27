"""Gets plain text out of an uploaded PDF, Word or text file, or out of a photo."""
import io

import docx
import pymupdf

from app.domain.guard import clean
from app.domain.privacy import PATTERNS, is_phone
from app.services.scan_reader import picture_to_pdf
from app.services.visible_text import read_pdf, read_word

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 60
PICTURES = ("png", "jpg", "jpeg", "webp")


class DocumentError(Exception):
    """The file cannot be read. `kind` picks the message shown on screen."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def extract_text(filename: str, data: bytes) -> str:
    """Read the visible text, or explain why it is not possible."""
    return read_file(filename, data)[0]


def read_file(filename: str, data: bytes) -> tuple[str, list[dict]]:
    """Read the text that a person can see, and list the hidden text that was left out."""
    if len(data) > MAX_BYTES:
        raise DocumentError("too_big")
    ending = filename.lower().rsplit(".", 1)[-1]
    try:
        if ending == "pdf":
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass:
                    raise DocumentError("locked")
                content, alerts = read_pdf(pdf, MAX_PAGES)
        elif ending in PICTURES:
            # A photo becomes a PDF page and then goes the same way as a scan.
            with picture_to_pdf(data) as pdf:
                content, alerts = read_pdf(pdf, MAX_PAGES)
        elif ending == "docx":
            content, alerts = read_word(docx.Document(io.BytesIO(data)))
        elif ending == "txt":
            content, alerts = data.decode("utf-8", errors="replace"), []
        else:
            raise DocumentError("wrong_type")
    except DocumentError:
        raise
    except Exception as error:  # damaged files raise many different types
        raise DocumentError("unreadable") from error
    # Characters that nobody sees can hide a message in any kind of file.
    content, more = clean(content)
    # Neither the text nor the pictures gave enough words. A photo of a certificate has fewer words than a page.
    if len(content.split()) < (8 if any(a["kind"] == "picture" for a in alerts) else 20):
        raise DocumentError("no_text")
    return content, alerts + more


def hide_contact_details(text: str) -> str:
    """Remove e-mail addresses, links and phone numbers for good, as soon as a file is added."""
    for kind in ("email", "link", "phone"):
        # is_phone keeps year ranges such as 2016 - 2021.
        text = PATTERNS[kind].sub(lambda m: m.group(0) if kind == "phone" and not is_phone(m.group(0)) else f"[{kind}]", text)
    return text
