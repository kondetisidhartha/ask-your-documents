"""Reading PDFs and finding passages, with the real search model."""

import pytest

from app.database import connect
from app.documents.pdf import PASSAGE_LENGTH, clean, read_pages, remove_page_number, split_pages
from app.documents.samples import SAMPLES
from app.errors import AppError
from app.search.find import combine, find_passages
from app.search.meaning import embed_passages, embed_question

HANDBOOK, COFFEE = (sample["id"] for sample in SAMPLES)


def test_reads_every_page(make_pdf):
    assert read_pages(make_pdf("First page.", "Second page.")) == ["First page.", "Second page."]


def test_repairs_line_breaks_and_removes_forbidden_characters():
    assert clean("A long sen-\ntence\nwith\x00 breaks. ") == "A long sentence with breaks."


def test_removes_printed_page_numbers_but_no_other_numbers():
    assert (
        remove_page_number("7\nBuy 7 apples and\n12\n7", 7).split() == "Buy 7 apples and 12".split()
    )


def test_explains_what_is_wrong_with_a_file(make_pdf, monkeypatch):
    monkeypatch.setattr("app.documents.pdf.MAX_PAGES", 1)
    for data, problem in (
        (b"hello", "not a PDF"),
        (b"%PDF-1.7 broken", "could not be read"),
        (make_pdf(""), "no text"),
        (make_pdf("a", "b"), "has 2 pages"),
        (make_pdf("a", password="x"), "password"),
    ):
        with pytest.raises(AppError, match=problem):
            read_pages(data)


def test_passages_are_short_and_stay_on_one_page():
    pages = [" ".join(f"Sentence {i} about something." for i in range(80)), "", "x" * 2000]
    passages = split_pages(pages)
    assert all(len(passage.text) <= PASSAGE_LENGTH for passage in passages)
    assert {passage.page for passage in passages} == {1, 3}
    first, second = passages[:2]
    assert second.text.startswith(first.text.split(". ")[-1][:12])  # One sentence is repeated.
    everything = " ".join(passage.text for passage in passages)
    assert all(f"Sentence {i} " in everything for i in range(80))


def test_similar_meanings_get_similar_numbers():
    question = embed_question("How do I get rid of limescale?")
    descaling, holidays = embed_passages(["Descale the machine monthly.", "You get 29 days off."])
    assert len(question) == 384
    assert dot(question, descaling) > dot(question, holidays) + 0.05


def dot(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True))


def test_both_searches_count_but_meaning_counts_more():
    assert combine([([1, 2], 1), ([2, 3], 0.1)]) == [2, 1, 3]
    assert combine([([1, 2], 1), ([3], 0.1)]) == [1, 2, 3]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("document", "question", "page"),
    [
        (HANDBOOK, "How much annual leave is there?", 4),  # Other words than the document
        (HANDBOOK, "Kompass", 9),  # An exact name
        (COFFEE, "Can I clean it with vinegar?", 8),
    ],
)
async def test_finds_the_right_page(document, question, page):
    async with connect() as db:
        passages = await find_passages(db, document, question)
    assert page in [passage["page"] for passage in passages]


@pytest.mark.anyio
async def test_searches_only_one_document_and_accepts_any_characters():
    async with connect() as db:
        for question in ("espresso", "' OR 1=1; -- & | ! :* <->", "the of and", "日本語"):
            for passage in await find_passages(db, HANDBOOK, question):
                assert "espresso" not in passage["text"].lower()
