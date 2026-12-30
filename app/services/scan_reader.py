"""Reads the words in scans and photos. It runs inside the app, so no picture is sent anywhere.

The reader is Tesseract, which is part of PyMuPDF. Its language file is in app/resources/ocr.
"""
import io
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps

MODEL = Path(__file__).resolve().parent.parent / "resources" / "ocr"
LANGUAGES = "eng"
# 200 dots per inch are enough for normal letters, and a page then takes one to three seconds.
DPI = 200
# Reading pictures is slow, so a very long scan is cut here and the person is told.
MAX_SCANS = 15
# A photo of a phone is larger than needed. A picture with too many points could also use up the memory.
MAX_SIDE, MAX_POINTS = 2400, 60_000_000


def has_picture(page: pymupdf.Page) -> bool:
    """True when a page shows a picture, so its words may be in there."""
    return bool(page.get_image_info())


def read_page(page: pymupdf.Page) -> list[tuple[str, pymupdf.Rect]]:
    """The lines of one page with their place, from the picture of the page."""
    found = page.get_textpage_ocr(language=LANGUAGES, dpi=DPI, full=True, tessdata=str(MODEL))
    return [("".join(s["text"] for s in line["spans"]), pymupdf.Rect(line["bbox"]))
            for block in page.get_text("dict", textpage=found)["blocks"] for line in block.get("lines", [])]


def picture_to_pdf(data: bytes) -> pymupdf.Document:
    """One photo as a PDF page, turned the right way up and made smaller."""
    with Image.open(io.BytesIO(data)) as photo:
        if photo.width * photo.height > MAX_POINTS:
            raise ValueError("too many points")
        # Phones save the photo as it was held and only note how to turn it.
        photo = ImageOps.exif_transpose(photo)
        if photo.mode in ("RGBA", "LA", "P"):
            # Clear parts become white, like paper.
            photo = photo.convert("RGBA")
            photo = Image.alpha_composite(Image.new("RGBA", photo.size, "white"), photo)
        photo = photo.convert("RGB")
        photo.thumbnail((MAX_SIDE, MAX_SIDE))
        plain = io.BytesIO()
        photo.save(plain, "JPEG", quality=92)
    pdf = pymupdf.open()
    # The longer side gets the length of an A4 page, so the letters have their normal size.
    scale = 842 / max(photo.size)
    page = pdf.new_page(width=photo.width * scale, height=photo.height * scale)
    page.insert_image(page.rect, stream=plain.getvalue())
    return pdf


def contrast(pixels: np.ndarray) -> int:
    """How far the letters stand out from the paper, from 0 to 255."""
    if not pixels.size:
        return 0
    gray = pixels.reshape(-1, 3).mean(axis=1)
    return int(np.percentile(gray, 99) - np.percentile(gray, 1))
