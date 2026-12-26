"""Turn a PDF into words with positions. Scanned pages go through local OCR."""

import io
import re
from dataclasses import dataclass, field

import pdfplumber
import pytesseract
from PIL import Image, ImageDraw

from .schemas import Box

MAX_PAGES = 30
RENDER_DPI = 130
OCR_DPI = 220
# Matches 123-45-6789, 123 45 6789 and the same with other dashes.
SSN = re.compile(r"(?<!\d)\d{3}[-\u2013\s]\d{2}[-\u2013\s]\d{4}(?!\d)")


class UnreadableDocument(ValueError):
    """The file cannot be processed. The message is safe to show to a user."""


@dataclass
class Word:
    text: str
    box: Box


@dataclass
class Page:
    lines: list[list[Word]] = field(default_factory=list)
    used_ocr: bool = False

    @property
    def text(self) -> str:
        return "\n".join(" ".join(w.text for w in line) for line in self.lines)

    @property
    def safe_text(self) -> str:
        """Page text with Social Security numbers masked."""
        return SSN.sub("[SSN REMOVED]", self.text)


def read_pdf(data: bytes) -> list[Page]:
    if not data.startswith(b"%PDF"):
        raise UnreadableDocument("This file is not a PDF.")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise UnreadableDocument(f"The PDF has more than {MAX_PAGES} pages.")
            return [_read_page(page) for page in pdf.pages]
    except UnreadableDocument:
        raise
    except pytesseract.TesseractNotFoundError as error:
        raise UnreadableDocument("Scanned page found, but Tesseract is not installed.") from error
    except Exception as error:
        raise UnreadableDocument("The PDF is damaged or password protected.") from error


def _read_page(page) -> Page:
    words = [
        Word(
            w["text"],
            Box(
                x0=w["x0"] / page.width,
                y0=w["top"] / page.height,
                x1=w["x1"] / page.width,
                y1=w["bottom"] / page.height,
            ),
        )
        for w in page.extract_words()
    ]
    if len(words) >= 5:
        return Page(_group_lines(words))
    image = page.to_image(resolution=OCR_DPI).original
    return Page(_group_lines(_ocr_words(image)), used_ocr=True)


def _ocr_words(image: Image.Image) -> list[Word]:
    data = pytesseract.image_to_data(image, config="--psm 6", output_type=pytesseract.Output.DICT)
    words = []
    for i, text in enumerate(data["text"]):
        if not text.strip() or float(data["conf"][i]) < 0:
            continue
        x, y = data["left"][i], data["top"][i]
        words.append(
            Word(
                text.strip(),
                Box(
                    x0=x / image.width,
                    y0=y / image.height,
                    x1=(x + data["width"][i]) / image.width,
                    y1=(y + data["height"][i]) / image.height,
                ),
            )
        )
    return words


def _group_lines(words: list[Word]) -> list[list[Word]]:
    """Words whose vertical centers are close belong to the same printed line."""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.box.y0 + w.box.y1) / 2):
        center = (word.box.y0 + word.box.y1) / 2
        if lines:
            first = lines[-1][0].box
            if abs(center - (first.y0 + first.y1) / 2) < 0.007:
                lines[-1].append(word)
                continue
        lines.append([word])
    return [sorted(line, key=lambda w: w.box.x0) for line in lines]


def render_page(data: bytes, page: Page, number: int) -> bytes:
    """PNG preview of a page with any SSN painted over."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        image = pdf.pages[number - 1].to_image(resolution=RENDER_DPI).original.convert("RGB")
    draw = ImageDraw.Draw(image)
    for line in page.lines:
        for box in _ssn_boxes(line):
            draw.rectangle(
                (
                    box.x0 * image.width - 2,
                    box.y0 * image.height - 2,
                    box.x1 * image.width + 2,
                    box.y1 * image.height + 2,
                ),
                fill="black",
            )
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _ssn_boxes(line: list[Word]) -> list[Box]:
    text, spans = "", []
    for word in line:
        start = len(text)
        text += word.text + " "
        spans.append((start, start + len(word.text), word.box))
    return [
        box
        for match in SSN.finditer(text)
        for start, end, box in spans
        if start < match.end() and end > match.start()
    ]
