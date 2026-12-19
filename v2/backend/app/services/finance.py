from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CashflowEntry, Deal, DealExpense, Invoice, Quote

VAT = Decimal("0.22")


async def deal_pnl(session: AsyncSession, deal: Deal) -> dict:
    quote = await session.scalar(
        select(Quote).where(Quote.deal_id == deal.id, Quote.is_current.is_(True))
    )
    economics = ((quote.result_data or {}).get("economics") if quote else {}) or {}
    calc = ((quote.result_data or {}).get("calc") if quote else {}) or {}
    revenue = Decimal(str(deal.amount or (quote.total_without_vat if quote else 0) or 0))
    purchase = Decimal(str(economics.get("purchase_rub") or (quote.purchase_rub if quote else 0) or 0))
    frame = Decimal(str(economics.get("frame_cost_rub") or calc.get("frame") or 0))
    installation = Decimal(str(economics.get("installation_rub") or calc.get("installation") or 0))
    delivery = Decimal(str(economics.get("delivery_rub") or calc.get("delivery") or 0))
    vat = (revenue * VAT).quantize(Decimal("0.01"))
    expenses = (await session.scalars(select(DealExpense).where(DealExpense.deal_id == deal.id))).all()
    extra = sum((row.amount for row in expenses), Decimal("0"))
    recorded_install = sum((row.amount for row in expenses if row.category == "installation"), Decimal("0"))
    if recorded_install:
        installation = recorded_install
        extra = extra - recorded_install
    net = revenue - purchase - frame - installation - delivery - extra
    invoices = (await session.scalars(select(Invoice).where(Invoice.deal_id == deal.id))).all()
    cash = (await session.scalars(select(CashflowEntry).where(CashflowEntry.deal_id == deal.id))).all()
    received = sum((row.amount for row in cash if row.direction == "in"), Decimal("0"))
    spent = sum((row.amount for row in cash if row.direction == "out"), Decimal("0"))
    return {
        "deal_id": str(deal.id),
        "title": deal.title,
        "revenue_without_vat": float(revenue),
        "purchase": float(purchase),
        "frame": float(frame),
        "installation": float(installation),
        "delivery": float(delivery),
        "other_expenses": float(extra),
        "vat": float(vat),
        "net_profit": float(net),
        "screen_profit": float(economics.get("screen_profit_rub") or (quote.screen_profit_rub if quote else 0) or 0),
        "margin": float(net),
        "received": float(received),
        "spent": float(spent),
        "expenses": [
            {
                "id": str(row.id),
                "category": row.category,
                "title": row.title,
                "amount": float(row.amount),
                "vat_amount": float(row.vat_amount or 0),
                "source": row.source,
            }
            for row in expenses
        ],
        "invoices": [
            {
                "id": str(item.id),
                "number": item.number,
                "kind": item.kind,
                "amount": float(item.amount),
                "status": item.status,
            }
            for item in invoices
        ],
    }
