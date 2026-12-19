from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.core.db import get_session
from app.models import CashflowEntry, Deal, Invoice, Quote
from app.services.bootstrap import next_number
from app.services.finance import deal_pnl

router = APIRouter(prefix="/api/finance", tags=["finance"], dependencies=[Depends(current_user)])


class CashIn(BaseModel):
    deal_id: UUID | None = None
    direction: str
    amount: float
    occurred_on: date
    purpose: str | None = None
    counterparty: str | None = None
    inn: str | None = None


@router.get("/cashflow")
async def cashflow(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(CashflowEntry).order_by(CashflowEntry.occurred_on.desc()))).all()
    return [
        {
            "id": str(item.id),
            "deal_id": str(item.deal_id) if item.deal_id else None,
            "direction": item.direction,
            "amount": float(item.amount),
            "occurred_on": item.occurred_on.isoformat(),
            "purpose": item.purpose,
            "counterparty": item.counterparty,
            "source": item.source,
        }
        for item in rows
    ]


@router.post("/cashflow")
async def add_cash(payload: CashIn, session: AsyncSession = Depends(get_session)) -> dict:
    row = CashflowEntry(
        deal_id=payload.deal_id,
        direction=payload.direction,
        amount=Decimal(str(payload.amount)),
        occurred_on=payload.occurred_on,
        purpose=payload.purpose,
        counterparty=payload.counterparty,
        inn=payload.inn,
        source="manual",
    )
    session.add(row)
    await session.commit()
    return {"id": str(row.id)}


@router.get("/pnl")
async def pnl(session: AsyncSession = Depends(get_session)) -> list[dict]:
    deals = (await session.scalars(select(Deal).order_by(Deal.updated_at.desc()))).all()
    return [await deal_pnl(session, deal) for deal in deals]


@router.get("/deals/{deal_id}/pnl")
async def one_pnl(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    deal = await session.get(Deal, deal_id)
    if deal is None:
        raise HTTPException(404, "Сделка не найдена")
    return await deal_pnl(session, deal)


@router.post("/deals/{deal_id}/invoices")
async def issue_invoices(deal_id: UUID, session: AsyncSession = Depends(get_session)) -> list[dict]:
    deal = await session.scalar(select(Deal).options(selectinload(Deal.company)).where(Deal.id == deal_id))
    quote = await session.scalar(select(Quote).where(Quote.deal_id == deal_id, Quote.is_current.is_(True)))
    if deal is None or quote is None:
        raise HTTPException(422, "Нужна сделка с актуальным КП")
    existing = (await session.scalars(select(Invoice).where(Invoice.deal_id == deal_id))).all()
    if existing:
        return [{"id": str(item.id), "number": item.number, "kind": item.kind, "amount": float(item.amount), "status": item.status} for item in existing]
    with_vat = Decimal(quote.total_with_vat)
    prepay = (with_vat * Decimal("0.8")).quantize(Decimal("0.01"))
    rest = with_vat - prepay
    created = []
    company_inn = deal.company.inn if deal.company else None
    for kind, amount in (("prepay_80", prepay), ("rest_20", rest)):
        number_n = await next_number(session, "invoice")
        invoice = Invoice(
            deal_id=deal.id,
            number=f"СЧ-{number_n:04d}",
            kind=kind,
            amount=amount,
            status="issued",
            company_inn=company_inn,
        )
        session.add(invoice)
        created.append(invoice)
    await session.commit()
    return [{"id": str(item.id), "number": item.number, "kind": item.kind, "amount": float(item.amount), "status": item.status} for item in created]


@router.get("/invoices")
async def invoices(session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await session.scalars(select(Invoice).order_by(Invoice.created_at.desc()))).all()
    return [
        {
            "id": str(item.id),
            "deal_id": str(item.deal_id),
            "number": item.number,
            "kind": item.kind,
            "amount": float(item.amount),
            "status": item.status,
        }
        for item in rows
    ]
