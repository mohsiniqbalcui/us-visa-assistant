"""Splits a PDF or Word file into the text a person can see and the text that is hidden from them.

Hidden text is the usual way to slip orders to an AI into a resume: white letters, tiny letters or an invisible layer.
It never reaches the rules or the AI. The reviewer sees what it said.
"""
import numpy as np
import pymupdf
from docx.enum.dml import MSO_THEME_COLOR

from app.domain.guard import alert
from app.services import scan_reader

# Smaller letters than this (in points) cannot be read on a printed page.
TINY = 3
# How different two colors must be, from 0 to 255, before a person sees letters on a background. Our guess.
SAME_COLOR, NO_CONTRAST = 24, 40
# Nearly transparent text counts as hidden. The scale goes to 255.
FAINT = 40
# A picture that covers this part of the page makes it a scan. The text layer of a scan is invisible on purpose.
SCAN = 0.5
# A page with a picture and fewer words than this is read from the picture. Our guess.
FEW_WORDS = 15
# Pages are drawn a little larger, so thin letters keep their color.
ZOOM = 1.5


def _pdf_kind(span: dict, box: pymupdf.Rect, pixels: np.ndarray, scan: bool) -> str:
    """Why a person cannot see this piece of text, or nothing when they can."""
    if span["size"] < TINY:
        return "tiny"
    x0, y0, x1, y1 = (max(0, int(v * ZOOM)) for v in box)
    area = pixels[y0:y1 + 1, x0:x1 + 1].reshape(-1, 3).astype(int)
    if not len(area):
        return "off_page"
    # The background is the most common color behind the text.
    colors, counts = np.unique(area, axis=0, return_counts=True)
    background = colors[counts.argmax()]
    visible_ink = np.abs(area - background).max() >= NO_CONTRAST
    if span.get("alpha", 255) < FAINT:
        # Searchable scans carry such a layer over the picture of the words. Keep it, but ask the reviewer to compare.
        return "scan" if scan and visible_ink else "invisible"
    color = np.array([span["color"] >> 16 & 255, span["color"] >> 8 & 255, span["color"] & 255])
    if np.abs(color - background).max() < SAME_COLOR:
        return "same_color"
    return "" if visible_ink else "covered"


def read_pdf(pdf: pymupdf.Document, max_pages: int) -> tuple[str, list[dict]]:
    """The visible text of a PDF, and a warning for each hidden part."""
    lines, alerts, scans, unread = [], [], 0, 0
    for page in list(pdf)[:max_pages]:
        # Draw the page, because only the picture shows what a person really sees.
        image = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), colorspace=pymupdf.csRGB, alpha=False)
        pixels = np.frombuffer(image.samples, np.uint8).reshape(image.height, image.width, 3)
        scan = any(abs(pymupdf.Rect(i["bbox"]) & page.rect) > SCAN * abs(page.rect) for i in page.get_image_info())
        hidden, before = [], len(lines)
        # Positions of text do not know that a page is turned, but the drawn picture does. The matrix brings them together.
        for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
            for line in block.get("lines", []):
                kept = ""
                for span in line["spans"]:
                    kind = _pdf_kind(span, pymupdf.Rect(span["bbox"]) * page.rotation_matrix, pixels, scan) if span["text"].strip() else ""
                    if kind:
                        hidden.append((kind, span["text"]))
                    if kind in ("", "scan"):
                        kept += span["text"]
                if kept.strip():
                    lines.append(kept)
        # A page with a picture and hardly any text is a scan, so read the words in the picture.
        if scan_reader.has_picture(page) and len(" ".join(lines[before:]).split()) < FEW_WORDS:
            if scans < scan_reader.MAX_SCANS:
                scans += 1
                words, faint = _read_scan(page, pixels)
                # The picture shows the whole page, so it replaces the few words that were found before.
                if len(words) > len(lines) - before:
                    lines[before:] = words
                    hidden += [("picture", " ".join(words))] if words else []
                hidden += faint
            else:
                unread += 1
        # Text outside the page is left out by the PDF library already. It is read here only for the warning.
        for span in page.get_texttrace():
            if not (pymupdf.Rect(span["bbox"]) * page.rotation_matrix).intersects(page.rect):
                hidden.append(("off_page", "".join(chr(c[0]) for c in span["chars"])))
        alerts += _joined(hidden)
    if unread:
        alerts.append(alert("scans_left_out", str(unread)))
    return "\n".join(lines), alerts


def _read_scan(page: pymupdf.Page, pixels: np.ndarray) -> tuple[list[str], list[tuple[str, str]]]:
    """The words in a picture. A program can also read letters that are too faint or too small for a person, so those are left out."""
    words, hidden = [], []
    for text, box in scan_reader.read_page(page):
        if not text.strip():
            continue
        x0, y0, x1, y1 = (max(0, int(v * ZOOM)) for v in box * page.rotation_matrix)
        if box.height < TINY:
            hidden.append(("tiny", text))
        elif scan_reader.contrast(pixels[y0:y1 + 1, x0:x1 + 1]) < NO_CONTRAST:
            hidden.append(("same_color", text))
        else:
            words.append(text)
    return words, hidden


def _joined(hidden: list[tuple[str, str]]) -> list[dict]:
    """One warning for each kind on a page, instead of one for each word."""
    kinds = dict.fromkeys(kind for kind, words in hidden if words.strip())
    return [alert(kind, " ".join(words for k, words in hidden if k == kind)) for kind in kinds]


def _setting(run, paragraph, read):
    """A Word setting comes from the text itself, or from its style, or from the style of the paragraph."""
    for font in (run.font, run.style.font if run.style else None, paragraph.style.font if paragraph.style else None):
        value = read(font) if font is not None else None
        if value is not None:
            return value
    return None


def _shaded(element) -> bool:
    """True when a Word element, or the table cell around it, has its own background color."""
    while element is not None:
        for properties in ("rPr", "pPr", "tcPr"):
            for fill in element.findall(f"./{{*}}{properties}/{{*}}shd"):
                value = next((v for k, v in fill.attrib.items() if k.endswith("}fill")), "auto")
                if value.lower() not in ("auto", "ffffff"):
                    return True
        element = element.getparent()
    return False


def _is_white(font) -> bool | None:
    """True for white letters, None when no color is set here."""
    color = font.color
    if color is None or color.type is None:
        return None
    # Word writes a stand-in color next to a theme color, so the theme color is read first.
    if color.theme_color is not None:
        return color.theme_color in (MSO_THEME_COLOR.BACKGROUND_1, MSO_THEME_COLOR.LIGHT_1)
    return color.rgb is not None and min(color.rgb) > 255 - SAME_COLOR


def _word_kind(run, paragraph, table) -> str:
    """Why a person cannot see this piece of a Word file, or nothing when they can."""
    if _setting(run, paragraph, lambda f: f.hidden):
        return "invisible"
    size = _setting(run, paragraph, lambda f: f.size)
    if size is not None and size.pt < TINY:
        return "tiny"
    if _setting(run, paragraph, _is_white) and not _shaded(run._r) and run.font.highlight_color is None:
        # A table design can give the row a dark background that is not written in the cell itself.
        plain = table is None or table.style is None or table.style.name in ("Normal Table", "Table Normal", "Table Grid")
        return "same_color" if plain else "unsure"
    return ""


def read_word(word) -> tuple[str, list[dict]]:
    """The visible text of a Word file, and a warning for each hidden part."""
    hidden, lines = [], []
    # Many resumes keep dates or skills in tables, so read those too.
    parts = [(p, None) for p in word.paragraphs]
    parts += [(p, table) for table in word.tables for row in table.rows for cell in row.cells for p in cell.paragraphs]
    for paragraph, table in parts:
        kept = ""
        for item in paragraph.iter_inner_content():
            # A link holds its own pieces of text.
            for run in getattr(item, "runs", [item]):
                kind = _word_kind(run, paragraph, table) if run.text.strip() else ""
                if kind:
                    hidden.append((kind, run.text))
                if kind in ("", "unsure"):
                    kept += run.text
        lines.append(kept)
    return "\n".join(lines), _joined(hidden)
