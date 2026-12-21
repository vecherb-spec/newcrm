from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, StoredFile

FOLDERS = ("documents", "configs", "firmware", "manuals", "photos")


async def project_archive(session: AsyncSession, deal_id: UUID) -> dict:
    files = (await session.scalars(select(StoredFile).where(StoredFile.deal_id == deal_id).order_by(StoredFile.created_at))).all()
    documents = (await session.scalars(select(Document).where(Document.deal_id == deal_id))).all()
    grouped = {folder: [] for folder in FOLDERS}
    for item in files:
        folder = item.folder if item.folder in grouped else "documents"
        grouped[folder].append(
            {
                "id": str(item.id),
                "filename": item.filename,
                "folder": folder,
                "doc_class": item.doc_class,
                "size": item.size,
                "meta": item.meta or {},
            }
        )
    return {
        "deal_id": str(deal_id),
        "folders": grouped,
        "documents": [{"id": str(item.id), "title": item.title, "status": item.status, "edo_status": item.edo_status} for item in documents],
    }


async def place_in_archive(session: AsyncSession, file_row: StoredFile, folder: str) -> None:
    if folder not in FOLDERS:
        folder = "documents"
    file_row.folder = folder
    await session.flush()
