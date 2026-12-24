"""Saves documents with their passages, and deletes uploads after a day."""

import asyncio
from uuid import UUID, uuid4

import psycopg

from ..errors import NotFoundError
from ..search.meaning import embed_passages
from .pdf import read_pages, split_pages

KEEP_UPLOADS = "24 hours"


async def save_document(
    db: psycopg.AsyncConnection, title: str, data: bytes, sample_id: UUID | None = None
) -> dict:
    # Reading and embedding keep the processor busy, so they must not block other requests.
    pages = await asyncio.to_thread(read_pages, data)
    passages = split_pages(pages)
    vectors = await asyncio.to_thread(embed_passages, [passage.text for passage in passages])

    document = {"id": sample_id or uuid4(), "title": title, "pages": len(pages)}
    await db.execute(
        "INSERT INTO documents (id, title, pages, is_sample) VALUES (%s, %s, %s, %s)",
        (*document.values(), sample_id is not None),
    )
    async with db.cursor() as cursor:
        await cursor.executemany(
            "INSERT INTO passages (document_id, page, text, meaning) VALUES (%s, %s, %s, %s)",
            [
                (document["id"], passage.page, passage.text, str(vector))
                for passage, vector in zip(passages, vectors, strict=True)
            ],
        )
    return document


async def get_document(db: psycopg.AsyncConnection, document_id: UUID) -> dict:
    cursor = await db.execute(
        """
        SELECT * FROM documents
        WHERE id = %s AND (is_sample OR created_at > now() - %s::interval)
        """,
        (document_id, KEEP_UPLOADS),
    )
    if not (document := await cursor.fetchone()):
        raise NotFoundError("This document does not exist any more. Please upload it again.")
    return document


async def delete_upload(db: psycopg.AsyncConnection, document_id: UUID) -> None:
    await db.execute("DELETE FROM documents WHERE id = %s AND NOT is_sample", (document_id,))


async def delete_old_data(db: psycopg.AsyncConnection) -> None:
    await db.execute(
        "DELETE FROM documents WHERE NOT is_sample AND created_at < now() - %s::interval",
        (KEEP_UPLOADS,),
    )
    await db.execute("DELETE FROM usage WHERE day < current_date - 1")
