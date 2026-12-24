"""Gets plain text out of an uploaded PDF, Word or text file."""
import io
import re

import docx
import pymupdf

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 60


class DocumentError(Exception):
    """The file cannot be read. `kind` picks the message shown on screen."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def extract_text(filename: str, data: bytes) -> str:
    """Read the text, or explain why it is not possible."""
    if len(data) > MAX_BYTES:
        raise DocumentError("too_big")
    ending = filename.lower().rsplit(".", 1)[-1]
    try:
        if ending == "pdf":
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass:
                    raise DocumentError("locked")
                content = "\n".join(page.get_text() for page in list(pdf)[:MAX_PAGES])
        elif ending == "docx":
            word = docx.Document(io.BytesIO(data))
            # Many resumes keep dates or skills in tables, so read those too.
            cells = [cell.text for table in word.tables for row in table.rows for cell in row.cells]
            content = "\n".join([p.text for p in word.paragraphs] + cells)
        elif ending == "txt":
            content = data.decode("utf-8", errors="replace")
        else:
            raise DocumentError("wrong_type")
    except DocumentError:
        raise
    except Exception as error:  # damaged files raise many different types
        raise DocumentError("unreadable") from error
    # A scanned page has pictures but no text.
    if len(content.split()) < 20:
        raise DocumentError("no_text")
    return content


def hide_contact_details(text: str) -> str:
    """Remove e-mail addresses, links and phone numbers before anything goes to a hosted model."""
    text = re.sub(r"\S+@\S+\.\S+", "[email]", text)
    text = re.sub(r"(https?://|www\.)\S+", "[link]", text)
    return re.sub(r"(?<!\w)\+?\(?\d[\d\s().-]{8,}\d(?!\w)", _phone, text)


def _phone(match: re.Match) -> str:
    """Hide a phone number but keep year ranges such as 2016 - 2021."""
    value = match.group(0)
    if re.fullmatch(r"\s*(19|20)\d\d\s*[-.]+\s*(19|20)\d\d\s*", value):
        return value
    return "[phone]" if len(re.sub(r"\D", "", value)) >= 9 else value
