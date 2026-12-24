"""Daily limits per visitor and for everybody together."""

import hashlib
from datetime import UTC, datetime

import psycopg
from fastapi import Request

from .errors import LimitReachedError


def get_visitor(request: Request) -> str:
    """A code for the visitor's address that changes every day. The address is never stored."""
    # Vercel sets this header itself, so a visitor cannot fake it there.
    address = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    return hashlib.sha256(f"{datetime.now(UTC).date()} {address}".encode()).hexdigest()[:20]


async def count_use(
    db: psycopg.AsyncConnection, visitor: str, action: str, per_visitor: int, per_day: int
) -> None:
    for who, limit, problem in (
        (visitor, per_visitor, f"You have reached today's limit of {per_visitor} {action}."),
        ("everybody", per_day, f"This demo has reached today's limit of {per_day} {action}."),
    ):
        # Counting and reading in one step, so parallel requests cannot slip past the limit.
        cursor = await db.execute(
            """
            INSERT INTO usage (visitor, action, count) VALUES (%s, %s, 1)
            ON CONFLICT (day, visitor, action) DO UPDATE SET count = usage.count + 1
            RETURNING count
            """,
            (who, action),
        )
        if (await cursor.fetchone())["count"] > limit:
            raise LimitReachedError(f"{problem} Please come back tomorrow.")
