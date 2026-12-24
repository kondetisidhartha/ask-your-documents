"""The endpoint that answers questions."""

import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from ..config import Settings, get_settings
from ..database import connect
from ..documents.samples import EXAMPLE_QUESTIONS
from ..documents.store import get_document
from ..limits import count_use, get_visitor
from ..search.find import find_passages
from .answer import write_answer
from .llm import LLM, get_llm

router = APIRouter(prefix="/api/questions", tags=["Questions"])


class Question(BaseModel):
    document_id: UUID
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=r"^[^\x00]*$"), Field(min_length=3)
    ] = Field(max_length=300)


@router.post("")
async def ask(
    question: Question,
    visitor: Annotated[str, Depends(get_visitor)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm: Annotated[LLM, Depends(get_llm)],
) -> StreamingResponse:
    """Sends two lines of JSON: first the passages, then the checked answer."""
    key = (question.document_id, question.text)
    async with connect() as db:
        await get_document(db, question.document_id)
        saved = await load_answer(db, *key) if key in EXAMPLE_QUESTIONS else None
        if not saved:
            await count_use(
                db,
                visitor,
                "questions",
                settings.questions_per_visitor,
                settings.questions_per_day,
            )
        passages = saved["passages"] if saved else await find_passages(db, *key)

    async def lines() -> AsyncIterator[str]:
        yield to_line({"passages": passages})
        if saved:
            yield to_line({"answer": saved["answer"], "is_saved": True})
            return
        answer = (await write_answer(question.text, passages, llm)).model_dump()
        yield to_line({"answer": answer, "is_saved": False})
        if key in EXAMPLE_QUESTIONS and answer["status"] in ("answered", "not_found"):
            await save_answer(*key, {"passages": passages, "answer": answer})

    return StreamingResponse(lines(), media_type="application/x-ndjson")


def to_line(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"


async def load_answer(db, document_id: UUID, text: str) -> dict | None:
    cursor = await db.execute(
        "SELECT result FROM saved_answers WHERE document_id = %s AND question = %s",
        (document_id, text),
    )
    row = await cursor.fetchone()
    return row and row["result"]


async def save_answer(document_id: UUID, text: str, result: dict) -> None:
    """Only for the example questions. What visitors write themselves is never saved."""
    async with connect() as db:
        await db.execute(
            "INSERT INTO saved_answers VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (document_id, text, json.dumps(result)),
        )
