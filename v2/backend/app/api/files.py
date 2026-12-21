from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.core.db import get_session
from app.kp.catalog_store import import_supplier_xlsx
from app.models import Deal, StoredFile
from app.storage import QuotaExceeded, deal_key, get_storage

router = APIRouter(prefix="/api", tags=["files"], dependencies=[Depends(current_user)])


@router.post("/deals/{deal_id}/files")
async def upload_file(
    deal_id: UUID,
    file: UploadFile = File(...),
    folder: str = "documents",
    doc_class: str = "other",
    session: AsyncSession = Depends(get_session),
) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    data = await file.read()
    filename = file.filename or "file.bin"
    try:
        stored = get_storage().put(deal_key(str(deal.id), filename), data, file.content_type)
    except QuotaExceeded as error:
        raise HTTPException(413, str(error)) from error
    row = StoredFile(
        deal_id=deal.id,
        storage_key=stored.key,
        filename=filename,
        content_type=file.content_type,
        size=stored.size,
        sha256=stored.sha256,
        kind="attachment",
        folder=folder,
        doc_class=doc_class,
    )
    session.add(row)
    await session.commit()
    return {"id": str(row.id), "filename": row.filename, "size": row.size}


@router.get("/files/{file_id}")
async def download_file(file_id: UUID, session: AsyncSession = Depends(get_session)) -> Response:
    row = await session.get(StoredFile, file_id)
    if row is None:
        raise HTTPException(404, "Файл не найден")
    data = get_storage().get(row.storage_key)
    filename = row.filename or str(row.id)
    ascii_name = filename.encode("ascii", "ignore").decode() or "file"
    return Response(
        content=data,
        media_type=row.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}",
        },
    )


@router.post("/kp/catalog/xlsx")
async def import_xlsx(file: UploadFile = File(...)) -> dict:
    payload = await file.read()
    try:
        return import_supplier_xlsx(payload, filename=file.filename or "price.xlsx")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
