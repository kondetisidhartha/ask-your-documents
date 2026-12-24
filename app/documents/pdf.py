"""Reads a PDF and splits each page into short passages."""

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from ..errors import AppError

MAX_PAGES = 60
MAX_CHARACTERS = 250_000
PASSAGE_LENGTH = 700  # Characters. Short enough to be precise, long enough to be understood.


@dataclass
class Passage:
    page: int
    text: str


def read_pages(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF-"):
        raise AppError("This is not a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise AppError("This PDF is protected with a password.")
        if len(reader.pages) > MAX_PAGES:
            raise AppError(f"This PDF has {len(reader.pages)} pages. The limit is {MAX_PAGES}.")
        pages = [
            clean(remove_page_number(page.extract_text(), number))
            for number, page in enumerate(reader.pages, start=1)
        ]
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise AppError("This PDF could not be read. It may be damaged.") from exc
    if not any(pages):
        raise AppError("This PDF contains no text. Scanned pages are not supported.")
    if sum(map(len, pages)) > MAX_CHARACTERS:
        raise AppError("This PDF contains too much text for the demo.")
    return pages


def remove_page_number(text: str, number: int) -> str:
    """A printed page number would look like a fact in the last sentence."""
    return re.sub(rf"(?m)^\s*{number}\s*$", "", text)


def clean(text: str) -> str:
    text = text.replace("\x00", "")  # PostgreSQL cannot store this character.
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # Words that were split at the end of a line
    return re.sub(r"\s+", " ", text).strip()


def split_pages(pages: list[str]) -> list[Passage]:
    """Passages never cross a page, because every answer must point to exactly one page."""
    passages = []
    for number, text in enumerate(pages, start=1):
        sentences = [
            part
            for sentence in re.split(r"(?<=[.!?:])\s+", text)
            for part in re.findall(rf".{{1,{PASSAGE_LENGTH}}}", sentence)
        ]
        current: list[str] = []
        for sentence in sentences:
            if current and len(" ".join([*current, sentence])) > PASSAGE_LENGTH:
                passages.append(Passage(number, " ".join(current)))
                # Repeat the last sentence, because the next one may refer to it.
                last = current[-1]
                current = [last] if len(last) + len(sentence) < PASSAGE_LENGTH else []
            current.append(sentence)
        if current:
            passages.append(Passage(number, " ".join(current)))
    return passages
