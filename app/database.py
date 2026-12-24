"""PostgreSQL holds the documents, the search index and the counters for the limits."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .config import get_settings

LOCAL_DATA = Path("local-data")

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY,
    title text NOT NULL,
    pages int NOT NULL,
    is_sample boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS passages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    page int NOT NULL,
    text text NOT NULL,
    meaning vector(384) NOT NULL,
    words tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);
CREATE INDEX IF NOT EXISTS passages_document ON passages (document_id);

CREATE TABLE IF NOT EXISTS saved_answers (
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    question text NOT NULL,
    result jsonb NOT NULL,
    PRIMARY KEY (document_id, question)
);

CREATE TABLE IF NOT EXISTS usage (
    day date NOT NULL DEFAULT current_date,
    visitor text NOT NULL,
    action text NOT NULL,
    count int NOT NULL,
    PRIMARY KEY (day, visitor, action)
);
"""


@lru_cache
def start_local_database():
    import pgserver  # Only installed for development

    return pgserver.get_server(LOCAL_DATA.resolve())


def database_url() -> str:
    url = get_settings().database_url
    return url.get_secret_value() if url else start_local_database().get_uri()


@asynccontextmanager
async def connect() -> AsyncIterator[psycopg.AsyncConnection]:
    """One transaction: it is saved at the end, or undone if something goes wrong.

    A serverless app has no long-lived process, so the pooling happens in the database service.
    Its pooler does not support prepared statements.
    """
    async with await psycopg.AsyncConnection.connect(
        database_url(), row_factory=dict_row, prepare_threshold=None, connect_timeout=15
    ) as connection:
        yield connection


async def create_tables() -> None:
    async with connect() as db:
        await db.execute(SCHEMA)
