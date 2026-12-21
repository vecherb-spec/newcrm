from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import UsdRate

CBR_URL = "https://www.cbr-xml-daily.ru/daily_json.js"


def rate_payload(row: UsdRate | None, *, fallback: float, fallback_date: str) -> dict:
    if row is None:
        return {
            "value": fallback,
            "date": fallback_date,
            "previous": None,
            "delta": None,
            "source": "fallback",
            "updated_at": None,
        }
    previous = float(row.previous_rate) if row.previous_rate is not None else None
    value = float(row.rate)
    return {
        "value": value,
        "date": row.rate_date,
        "previous": previous,
        "delta": None if previous is None else round(value - previous, 4),
        "source": row.source,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def latest_rate(session: AsyncSession) -> UsdRate | None:
    return await session.scalar(select(UsdRate).order_by(UsdRate.created_at.desc()))


async def refresh_cbr_rate(session: AsyncSession, *, force: bool = False) -> dict:
    settings = get_settings()
    current = await latest_rate(session)
    if settings.cbr_rate_override:
        value = Decimal(str(settings.cbr_rate_override))
        if current is None or Decimal(str(current.rate)) != value or force:
            previous = current.rate if current else None
            row = UsdRate(rate=value, rate_date=datetime.now(UTC).date().isoformat(), previous_rate=previous, source="override")
            session.add(row)
            await session.flush()
            current = row
        return rate_payload(current, fallback=float(value), fallback_date=current.rate_date if current else "")
    stale = current is None or current.updated_at is None or current.updated_at < datetime.now(UTC) - timedelta(hours=6)
    if current is not None and not stale and not force:
        return rate_payload(current, fallback=float(current.rate), fallback_date=current.rate_date)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(CBR_URL)
            response.raise_for_status()
            payload = response.json()
        value = Decimal(str(payload["Valute"]["USD"]["Value"]))
        rate_date = str(payload.get("Date") or "")[:10]
        previous = current.rate if current else None
        if current and current.rate_date == rate_date and Decimal(str(current.rate)) == value and not force:
            return rate_payload(current, fallback=float(value), fallback_date=rate_date)
        row = UsdRate(rate=value, rate_date=rate_date, previous_rate=previous, source="cbr")
        session.add(row)
        await session.flush()
        return rate_payload(row, fallback=float(value), fallback_date=rate_date)
    except Exception:
        if current is not None:
            data = rate_payload(current, fallback=float(current.rate), fallback_date=current.rate_date)
            data["source"] = "cache"
            return data
        return rate_payload(None, fallback=84.41, fallback_date="fallback")
