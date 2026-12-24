"""Prepares the database: uv run python -m app.setup

Run it once for every database, and again after changing the samples.
"""

import asyncio
import sys

from .answers.answer import write_answer
from .answers.llm import get_llm
from .answers.router import save_answer
from .config import get_settings
from .database import connect, create_tables
from .documents.samples import PDF_FOLDER, SAMPLES
from .documents.store import save_document
from .search.find import find_passages


async def load_samples() -> None:
    async with connect() as db:
        await db.execute("DELETE FROM documents WHERE is_sample")
        for sample in SAMPLES:
            data = (PDF_FOLDER / f"{sample['file']}.pdf").read_bytes()
            await save_document(db, sample["title"], data, sample["id"])


async def save_example_answers() -> None:
    """Visitors get these answers immediately, even when the free AI limit is reached."""
    llm = get_llm(get_settings())
    for sample in SAMPLES:
        for question in sample["questions"]:
            async with connect() as db:
                passages = await find_passages(db, sample["id"], question)
            answer = await write_answer(question, passages, llm)
            print(f"{answer.status:12} {question}\n{'':12} {answer.text}")
            if answer.status in ("answered", "not_found"):
                result = {"passages": passages, "answer": answer.model_dump()}
                await save_answer(sample["id"], question, result)


async def main() -> None:
    await create_tables()
    await load_samples()
    print(f"Saved {len(SAMPLES)} sample documents.")
    if "--answers" in sys.argv:
        await save_example_answers()


if __name__ == "__main__":
    asyncio.run(main())
