"""Endpoints for the list of samples and for uploads."""

from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..database import connect
from ..errors import AppError
from ..limits import count_use, get_visitor
from .samples import SAMPLES
from .store import delete_old_data, delete_upload, save_document

MAX_BYTES = 4_000_000  # Vercel accepts requests up to 4.5 MB.

router = APIRouter(prefix="/api/documents", tags=["Documents"])


class Sample(BaseModel):
    id: UUID
    title: str
    about: str
    file: str
    questions: list[str]


class Document(BaseModel):
    id: UUID
    title: str
    pages: int


@router.get("")
async def list_samples() -> list[Sample]:
    """Uploads are not listed. Only the person who uploaded a file knows its ID."""
    return SAMPLES


@router.post("", status_code=201)
async def upload(
    file: Annotated[UploadFile, File()],
    visitor: Annotated[str, Depends(get_visitor)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Document:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError("This file is too large. The limit is 4 MB.")
    async with connect() as db:
        await count_use(
            db, visitor, "uploads", settings.uploads_per_visitor, settings.uploads_per_day
        )
    async with connect() as db:
        await delete_old_data(db)
        title = PurePath(file.filename or "Document").stem.replace("\x00", "")[:100] or "Document"
        return await save_document(db, title, data)


@router.delete("/{document_id}", status_code=204)
async def delete(document_id: UUID) -> None:
    async with connect() as db:
        await delete_upload(db, document_id)
