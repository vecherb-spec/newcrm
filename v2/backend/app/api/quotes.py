from urllib.parse import quote as quote_header
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.db import get_session
from app.kp.catalog_store import summary
from app.kp.engine import PROCESSORS
from app.models import Deal, Quote
from app.services.quotes import (
    catalog_modules,
    current_cbr_rate,
    nearest_16x9,
    preview_quote,
    purchase_export,
    quote_pdf_bytes,
    save_quote,
    snap_size,
)

router = APIRouter(prefix="/api", tags=["quotes"], dependencies=[Depends(current_user)])


class QuoteIn(BaseModel):
    width_mm: int
    height_mm: int
    pitch: float
    env: str = "indoor"
    placement: str = "wall"
    construction: str = "monolith"
    hz: int = 3840
    module: str | None = None
    video_inputs: int = 1
    screen_count: int = 1
    work_mode: str = "install"
    rate: float | None = None
    processor: str | None = None
    snap: bool = False
    extras: list[dict] | None = None
    frame_override: int | None = None
    install_override: int | None = None
    delivery_override: int | None = None


@router.get("/kp/options")
async def kp_options() -> dict:
    rate, rate_date = current_cbr_rate()
    return {
        "modules": catalog_modules(),
        "processors": list(PROCESSORS),
        "rate": {"value": rate, "date": rate_date},
        "catalog": summary(),
    }


@router.get("/kp/snap")
async def kp_snap(width_mm: int, height_mm: int, construction: str = "monolith", ratio: str | None = None) -> dict:
    if ratio == "16:9":
        width, height = nearest_16x9(width_mm, construction)
    else:
        width, height = snap_size(width_mm, height_mm, construction)
    return {"width_mm": width, "height_mm": height}


@router.post("/kp/preview")
async def kp_preview(payload: QuoteIn) -> dict:
    try:
        return preview_quote(payload.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/deals/{deal_id}/quotes")
async def create_quote(deal_id: UUID, payload: QuoteIn, session: AsyncSession = Depends(get_session)) -> dict:
    deal = await session.scalar(select(Deal).options(selectinload(Deal.company), selectinload(Deal.contact)).where(Deal.id == deal_id))
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    try:
        quote = await save_quote(session, deal, payload.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    await session.commit()
    return {
        "id": str(quote.id),
        "number": quote.number,
        "version": quote.version,
        "filename": quote.filename,
        "result": quote.result_data,
        "total_without_vat": float(quote.total_without_vat),
        "screen_profit_rub": float(quote.screen_profit_rub),
        "profit_rub": float(quote.profit_rub),
        "pdf_file_id": str(quote.pdf_file_id) if quote.pdf_file_id else None,
    }


@router.get("/quotes/{quote_id}/pdf")
async def quote_pdf(quote_id: UUID, session: AsyncSession = Depends(get_session)) -> Response:
    quote = await session.get(Quote, quote_id)
    if quote is None:
        raise HTTPException(404, "КП не найдено")
    pdf = await quote_pdf_bytes(session, quote)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"kp-{quote.number}.pdf\"; filename*=UTF-8''{quote_header(quote.filename)}"
            )
        },
    )


@router.get("/quotes/{quote_id}/purchase")
async def quote_purchase(quote_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    quote = await session.get(Quote, quote_id)
    if quote is None:
        raise HTTPException(404, "КП не найдено")
    return purchase_export(quote)


@router.post("/kp/catalog/import")
async def import_price(session: AsyncSession = Depends(get_session)) -> dict:
    raise HTTPException(405, "Загрузите xlsx через multipart")
