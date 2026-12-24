"""Finds the passages of one document that fit a question best."""

import asyncio
from typing import Literal
from uuid import UUID

import psycopg

from .meaning import embed_question

Mode = Literal["words", "meaning", "both"]

CANDIDATES = 12
RESULTS = 5

# Measured with evals/run.py: equal weights push good results down, but a little keyword search
# finds exact terms that the meaning search misses.
WORDS_WEIGHT = 0.1

BY_MEANING = """
    SELECT id FROM passages WHERE document_id = %(document)s
    ORDER BY meaning <=> %(vector)s::vector, id LIMIT %(limit)s
"""

# One shared word is enough. The words are cleaned by PostgreSQL first, so a visitor cannot
# write search operators.
BY_WORDS = """
    WITH search AS (
        SELECT replace(plainto_tsquery('english', %(question)s)::text, '&', '|')::tsquery AS query
    )
    SELECT id FROM passages, search
    WHERE document_id = %(document)s AND words @@ query
    ORDER BY ts_rank_cd(words, query, 1) DESC, id LIMIT %(limit)s
"""


async def find_passages(
    db: psycopg.AsyncConnection, document: UUID, question: str, mode: Mode = "both"
) -> list[dict]:
    values = {"document": document, "question": question, "limit": CANDIDATES}
    rankings = []
    if mode != "words":
        vector = await asyncio.to_thread(embed_question, question)
        rankings.append((await fetch_ids(db, BY_MEANING, values | {"vector": str(vector)}), 1))
    if mode != "meaning":
        rankings.append((await fetch_ids(db, BY_WORDS, values), WORDS_WEIGHT))
    ids = combine(rankings)[:RESULTS]
    cursor = await db.execute("SELECT id, page, text FROM passages WHERE id = ANY(%s)", (ids,))
    found = {row["id"]: row for row in await cursor.fetchall()}
    return [{"page": found[i]["page"], "text": found[i]["text"]} for i in ids]


async def fetch_ids(db: psycopg.AsyncConnection, query: str, values: dict) -> list[int]:
    return [row["id"] for row in await (await db.execute(query, values)).fetchall()]


def combine(rankings: list[tuple[list[int], float]]) -> list[int]:
    """Reciprocal rank fusion: each list gives points for a good place.

    The scores of the two searches cannot be compared directly, but the places can.
    """
    points: dict[int, float] = {}
    for ranking, weight in rankings:
        for place, passage in enumerate(ranking, start=1):
            points[passage] = points.get(passage, 0) + weight / (60 + place)
    return sorted(points, key=lambda passage: -points[passage])
