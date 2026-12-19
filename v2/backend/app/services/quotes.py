from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.kp.catalog_store import load as load_catalog
from app.kp.engine import (
    build_quote_items,
    calculate_hardware,
    internal_economics,
    kp_file_name,
    kp_type,
    quote_totals,
)
from app.kp.hw_calc import cbr_rate, load_rules
from app.kp.render import commercial_document, render_kp_pdf
from app.models import Deal, Quote, StoredFile
from app.services.bootstrap import next_number
from app.storage import deal_key, get_storage


def current_cbr_rate() -> tuple[float, str]:
    settings = get_settings()
    if settings.cbr_rate_override:
        return float(settings.cbr_rate_override), date.today().isoformat()
    cached = Path(__file__).resolve().parents[1] / "kp" / "ref" / "usd_rate.json"
    try:
        rate, rate_date = cbr_rate(load_rules())
        return float(rate), str(rate_date)
    except Exception:
        if cached.is_file():
            data = json.loads(cached.read_text(encoding="utf-8"))
            return float(data.get("cbr") or data.get("rate")), str(data.get("date") or "")
        return 84.41, "fallback"


def catalog_modules() -> list[dict]:
    catalog = load_catalog()
    modules = []
    for item in catalog.get("modules") or []:
        if int(item.get("hz") or 0) == 1920:
            continue
        modules.append(item)
    modules.sort(key=lambda item: (item.get("env") != "Интерьер", item.get("pitch") or 0, item.get("hz") or 0))
    return modules


def preview_quote(payload: dict) -> dict:
    rate = float(payload.get("rate") or current_cbr_rate()[0])
    env = payload.get("env") or "indoor"
    placement = payload.get("placement") or "wall"
    construction = payload.get("construction") or ("monolith" if env == "indoor" and placement == "wall" else None)
    work_mode = payload.get("work_mode") or "install"
    calc = calculate_hardware(
        int(payload["width_mm"]),
        int(payload["height_mm"]),
        float(payload["pitch"]),
        env=env,
        placement=placement,
        hz=int(payload.get("hz") or 3840),
        rate=rate,
        screen_count=int(payload.get("screen_count") or 1),
        needs_installation=work_mode != "none",
        use_chef=work_mode == "chef",
        module=payload.get("module") or None,
        construction=construction,
        video_inputs=int(payload.get("video_inputs") or 1),
        install_override=payload.get("install_override"),
        frame_override=payload.get("frame_override"),
        delivery_override=payload.get("delivery_override"),
    )
    items = build_quote_items(calc)
    totals = quote_totals(items)
    economics = internal_economics(calc, totals)
    return {"calc": calc, "items": items, "totals": totals, "economics": economics}


async def save_quote(session: AsyncSession, deal: Deal, payload: dict) -> Quote:
    built = preview_quote(payload)
    current_rows = (
        await session.scalars(select(Quote).where(Quote.deal_id == deal.id, Quote.is_current.is_(True)))
    ).all()
    version = 1
    for row in current_rows:
        row.is_current = False
        version = max(version, row.version + 1)
    if current_rows:
        version = max(row.version for row in current_rows) + 1
    number_n = await next_number(session, "quote")
    number = f"ML-{number_n:04d}"
    kind = kp_type(built["calc"]["placement"], built["calc"]["env"])
    filename = kp_file_name(built["calc"]["size"][0], built["calc"]["size"][1], built["calc"]["pitch"], kind)
    document = commercial_document(
        built["calc"],
        built["items"],
        number=number,
        issued=date.today(),
        customer=(deal.company.name if deal.company else deal.title),
    )
    pdf = render_kp_pdf(document)
    stored = get_storage().put(deal_key(str(deal.id), filename), pdf, "application/pdf")
    file_row = StoredFile(
        deal_id=deal.id,
        storage_key=stored.key,
        filename=filename,
        content_type="application/pdf",
        size=stored.size,
        sha256=stored.sha256,
        kind="quote",
    )
    session.add(file_row)
    await session.flush()
    quote = Quote(
        deal_id=deal.id,
        version=version,
        is_current=True,
        number=number,
        filename=filename,
        input_data=payload,
        result_data=built,
        total_without_vat=Decimal(built["totals"]["without_vat"]),
        total_with_vat=Decimal(built["totals"]["with_vat"]),
        purchase_rub=Decimal(built["economics"]["purchase_rub"]),
        screen_profit_rub=Decimal(built["economics"]["screen_profit_rub"]),
        frame_cost_rub=Decimal(built["economics"]["frame_cost_rub"]),
        profit_rub=Decimal(built["economics"]["profit_rub"]),
        pdf_file_id=file_row.id,
    )
    session.add(quote)
    deal.amount = Decimal(built["totals"]["without_vat"])
    deal.width_mm = int(payload["width_mm"])
    deal.height_mm = int(payload["height_mm"])
    deal.pitch = Decimal(str(payload["pitch"]))
    deal.env = payload.get("env") or deal.env
    deal.placement = payload.get("placement") or deal.placement
    deal.construction = payload.get("construction") or deal.construction
    deal.installation = payload.get("work_mode") or deal.installation
    await session.flush()
    return quote


def purchase_export(quote: Quote) -> dict:
    calc = (quote.result_data or {}).get("calc") or {}
    economics = (quote.result_data or {}).get("economics") or {}
    return {
        "quote_number": quote.number,
        "module": calc.get("module"),
        "processor": calc.get("processor"),
        "bom": calc.get("bom") or [],
        "purchase_rub": float(quote.purchase_rub),
        "frame_cost_rub": float(quote.frame_cost_rub),
        "screen_profit_rub": float(quote.screen_profit_rub),
        "valid_until": (date.today() + timedelta(days=14)).isoformat(),
        "economics": economics,
    }


async def quote_pdf_bytes(session: AsyncSession, quote: Quote) -> bytes:
    if quote.pdf_file_id:
        file_row = await session.get(StoredFile, quote.pdf_file_id)
        if file_row:
            return get_storage().get(file_row.storage_key)
    built = quote.result_data
    document = commercial_document(
        built["calc"],
        built["items"],
        number=quote.number,
        issued=quote.created_at.date(),
    )
    return render_kp_pdf(document)
