import json
from datetime import date, datetime
from urllib.parse import quote as urlquote
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_session
from app.integrations.dadata import find_party
from app.integrations.radist_files import upload_and_send
from app.kp.catalog_store import (
    import_json,
    import_supplier_xlsx,
    update_price,
)
from app.kp.catalog_store import (
    search as search_catalog,
)
from app.kp.catalog_store import (
    summary as catalog_summary,
)
from app.modules.auth.router import CurrentUser
from app.modules.crm.models import Lead
from app.modules.kp.models import (
    BossMessage,
    LegalEntity,
    OfficeTemplate,
    QuoteDispatch,
    ScreenQuote,
)
from app.modules.kp.service import (
    boss_is_thinking,
    build_calculation,
    client_context,
    cover_for_quote,
    create_project_from_quote,
    create_purchase,
    default_entity,
    ensure_legal_entities,
    entity_context,
    moscow_is_late,
    pdf_for_quote,
    recent_dialog,
    reconcile_boss_thread,
    record_boss_message,
    save_quote,
)
from app.office.blanks import KINDS, blank_bytes, docx_to_pdf, render_docx

router = APIRouter(tags=["Medialive KP"])


class CalcIn(BaseModel):
    width_mm: int = Field(gt=0, le=100_000)
    height_mm: int = Field(gt=0, le=100_000)
    pitch: str | float | None = None
    viewing_distance_m: float | None = None
    env: str = "indoor"
    placement: str = "wall"
    hz: int = 3840
    rate: float = Field(gt=0)
    screen_count: int = 1
    needs_installation: bool = True
    use_chef: bool = False
    install_override: int | None = None
    frame_override: int | None = None
    delivery_override: int | None = None
    contractors_rub: int = 0
    other_expenses_rub: int = 0
    module: str | None = None
    construction: str | None = None
    video_inputs: int = Field(default=1, ge=1, le=128)


class SendIn(BaseModel):
    text: str = Field(min_length=1)
    connection: str = "telegram"
    confirm_resend: bool = False
    confirm_late: bool = False


class BossIn(BaseModel):
    text: str = Field(min_length=1)


class PricePatch(BaseModel):
    name: str = Field(min_length=1)
    usd: float = Field(ge=0)


class EntityIn(BaseModel):
    code: str
    name: str
    full_name: str
    inn: str
    kpp: str | None = None
    ogrn: str | None = None
    address: str | None = None
    bank_name: str | None = None
    bank_account: str | None = None
    bank_corr_account: str | None = None
    bik: str | None = None
    phone: str | None = None
    email: str | None = None
    director_name: str | None = None
    director_title: str | None = None
    is_default: bool = False


def _admin(user: object) -> None:
    role = getattr(user, "role", None)
    if str(getattr(role, "value", role)) != "ADMIN":
        raise HTTPException(status_code=403, detail="Нужна роль администратора")


def _public_quote(quote: ScreenQuote) -> dict:
    data = quote.result_data
    return {
        "id": str(quote.id),
        "lead_id": str(quote.lead_id),
        "version": quote.version,
        "number": quote.number,
        "filename": quote.filename,
        "is_current": quote.is_current,
        "totals": data["totals"],
        "economics": data["economics"],
        "calc": {key: data["calc"][key] for key in data["calc"] if key != "bom"},
        "bom": data["calc"]["bom"],
        "flags": data["calc"]["flags"],
        "input": quote.input_data,
    }


async def _lead(session: AsyncSession, lead_id: UUID) -> Lead:
    lead = await session.scalar(select(Lead).where(Lead.id == lead_id).options(selectinload(Lead.contact)))
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    return lead


@router.get("/kp/screen-options")
async def screen_options(_: CurrentUser) -> dict:
    from pathlib import Path

    from app.kp.engine import module_passport
    from app.kp.hw_calc import cbr_rate, load_rules

    rules = load_rules()
    catalog = json.loads(Path(rules["catalog"]).read_text(encoding="utf-8"))
    rate, rate_date = cbr_rate(rules)
    modules = []
    for item in catalog.get("modules") or []:
        passport = module_passport(item["name"])
        modules.append(
            {
                "name": item["name"],
                "env": item.get("env"),
                "pitch": item.get("pitch"),
                "hz": item.get("hz"),
                "w": item.get("w"),
                "h": item.get("h"),
                "usd": item.get("usd"),
                "led": passport.get("led"),
                "brightness_nit": passport.get("brightness_nit"),
                "ip": passport.get("ip"),
                "scan": passport.get("scan"),
                "module_resolution": passport.get("resolution"),
            }
        )
    return {
        "modules": modules,
        "rate": {"value": rate, "date": rate_date, "markup_pct": 0},
        "brightness_by_env": rules.get("brightness") or {},
    }


@router.post("/kp/preview")
async def preview_calculation(payload: CalcIn, _: CurrentUser) -> dict:
    try:
        return await build_calculation(payload.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/leads/{lead_id}/kp", status_code=201)
async def create_kp(lead_id: UUID, payload: CalcIn, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    lead = await _lead(session, lead_id)
    try:
        quote = await save_quote(session, lead, payload.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    await session.commit()
    return _public_quote(quote)


@router.get("/leads/{lead_id}/kp")
async def list_kp(lead_id: UUID, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = await session.scalars(
        select(ScreenQuote).where(ScreenQuote.lead_id == lead_id).order_by(ScreenQuote.version.desc())
    )
    return [_public_quote(row) for row in rows]


@router.get("/kp/{quote_id}.pdf")
async def kp_pdf(quote_id: UUID, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> Response:
    quote = await session.get(ScreenQuote, quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="КП не найдено")
    lead = await _lead(session, quote.lead_id)
    customer = lead.contact.company if lead.contact and lead.contact.company else (lead.contact.name if lead.contact else "")
    pdf = pdf_for_quote(quote, customer=customer or "")
    filename = quote.filename.replace('"', "")
    disposition = f"attachment; filename*=UTF-8''{urlquote(filename)}"
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": disposition})


@router.get("/leads/{lead_id}/kp/message")
async def preview_message(lead_id: UUID, user: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    lead = await _lead(session, lead_id)
    quote = await session.scalar(
        select(ScreenQuote).where(ScreenQuote.lead_id == lead_id, ScreenQuote.is_current.is_(True))
    )
    if quote is None:
        raise HTTPException(status_code=404, detail="Сначала сделайте расчёт")
    recent = await recent_dialog(session, lead_id)
    sent = await session.scalar(select(QuoteDispatch.id).where(QuoteDispatch.quote_id == quote.id, QuoteDispatch.status == "sent"))
    text = cover_for_quote(quote, client_name=lead.contact.name if lead.contact else None, manager=user.full_name, recent=recent)
    return {
        "text": text,
        "filename": quote.filename,
        "already_sent": sent is not None,
        "late": moscow_is_late(),
        "quote_id": str(quote.id),
    }


@router.post("/leads/{lead_id}/kp/send")
async def send_kp(lead_id: UUID, payload: SendIn, user: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    lead = await _lead(session, lead_id)
    quote = await session.scalar(
        select(ScreenQuote).where(ScreenQuote.lead_id == lead_id, ScreenQuote.is_current.is_(True))
    )
    if quote is None:
        raise HTTPException(status_code=404, detail="Сначала сделайте расчёт")
    sent = await session.scalar(select(QuoteDispatch.id).where(QuoteDispatch.quote_id == quote.id, QuoteDispatch.status == "sent"))
    if sent and not payload.confirm_resend:
        raise HTTPException(status_code=409, detail="Это КП уже отправлялось. Подтвердите повторную отправку.")
    if moscow_is_late() and not payload.confirm_late:
        raise HTTPException(status_code=409, detail="Сейчас после 20:00 по Москве. Подтвердите отправку.")
    chat = lead.contact.radist_chat_id if lead.contact else None
    if not chat:
        raise HTTPException(status_code=409, detail="У контакта нет radist_chat_id")
    settings = get_settings()
    connection = settings.radist_connection_max if payload.connection == "max" else settings.radist_connection_telegram
    pdf = pdf_for_quote(quote, customer=lead.contact.name if lead.contact else "")
    try:
        result = await upload_and_send(
            settings,
            chat_id=str(chat),
            connection_id=connection,
            filename=quote.filename,
            pdf=pdf,
            text=payload.text,
        )
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    dispatch = QuoteDispatch(
        lead_id=lead.id,
        quote_id=quote.id,
        filename=quote.filename,
        body=payload.text,
        connection_id=connection,
        chat_id=str(chat),
        status="sent",
        external_message_id=str(result.get("message_id") or result.get("id") or ""),
        file_name_confirmed=result.get("file_name_confirmed"),
        sent_at=datetime_now(),
    )
    session.add(dispatch)
    await session.commit()
    return {"status": "sent", "file_name": result.get("file_name_confirmed"), "filename": quote.filename}


def datetime_now() -> datetime:
    return datetime.now(ZoneInfo("Europe/Moscow"))


@router.post("/leads/{lead_id}/purchase", status_code=201)
async def purchase_from_kp(lead_id: UUID, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    quote = await session.scalar(select(ScreenQuote).where(ScreenQuote.lead_id == lead_id, ScreenQuote.is_current.is_(True)))
    if quote is None:
        raise HTTPException(status_code=404, detail="Нет расчёта")
    order = await create_purchase(session, quote)
    await session.commit()
    return {"id": str(order.id), "number": order.number, "total_rub": float(order.total_rub)}


@router.post("/leads/{lead_id}/execution", status_code=201)
async def execution_from_kp(lead_id: UUID, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    lead = await _lead(session, lead_id)
    quote = await session.scalar(select(ScreenQuote).where(ScreenQuote.lead_id == lead_id, ScreenQuote.is_current.is_(True)))
    if quote is None:
        raise HTTPException(status_code=404, detail="Нет расчёта")
    project = await create_project_from_quote(session, lead, quote)
    await session.commit()
    return {"project_id": str(project.id)}


@router.get("/settings/legal-entities")
async def list_entities(_: CurrentUser, session: AsyncSession = Depends(get_session)) -> list[dict]:
    await ensure_legal_entities(session)
    await session.commit()
    rows = await session.scalars(select(LegalEntity).order_by(LegalEntity.name))
    return [entity_context(row) | {"id": str(row.id), "code": row.code, "is_default": row.is_default} for row in rows]


@router.post("/settings/legal-entities", status_code=201)
async def add_entity(payload: EntityIn, user: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    _admin(user)
    entity = LegalEntity(**payload.model_dump())
    session.add(entity)
    await session.commit()
    return {"id": str(entity.id)}


class EntityPatch(BaseModel):
    name: str | None = None
    full_name: str | None = None
    inn: str | None = None
    kpp: str | None = None
    ogrn: str | None = None
    address: str | None = None
    bank_name: str | None = None
    bank_account: str | None = None
    bank_corr_account: str | None = None
    bik: str | None = None
    phone: str | None = None
    email: str | None = None
    director_name: str | None = None
    director_title: str | None = None
    is_default: bool | None = None


@router.patch("/settings/legal-entities/{entity_id}")
async def update_entity(
    entity_id: UUID,
    payload: EntityPatch,
    user: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> dict:
    _admin(user)
    entity = await session.get(LegalEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Юрлицо не найдено")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("is_default"):
        others = await session.scalars(select(LegalEntity).where(LegalEntity.id != entity_id))
        for other in others:
            other.is_default = False
    for field, value in updates.items():
        setattr(entity, field, value)
    await session.commit()
    await session.refresh(entity)
    return entity_context(entity) | {"id": str(entity.id), "code": entity.code, "is_default": entity.is_default}


@router.delete("/settings/legal-entities/{entity_id}", status_code=204)
async def delete_entity(
    entity_id: UUID,
    user: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> Response:
    _admin(user)
    entity = await session.get(LegalEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Юрлицо не найдено")
    await session.delete(entity)
    await session.commit()
    return Response(status_code=204)


@router.get("/office/templates")
async def list_templates(_: CurrentUser, session: AsyncSession = Depends(get_session)) -> list[dict]:
    await _ensure_templates(session)
    await session.commit()
    rows = await session.scalars(select(OfficeTemplate).order_by(OfficeTemplate.name))
    return [{"id": str(row.id), "kind": row.kind, "name": row.name, "filename": row.filename} for row in rows]


async def _ensure_templates(session: AsyncSession) -> None:
    existing = {row.kind for row in await session.scalars(select(OfficeTemplate.kind))}
    for kind, title in KINDS.items():
        if kind in existing:
            continue
        session.add(OfficeTemplate(kind=kind, name=title, filename=f"{kind}.docx", content=blank_bytes(kind)))
    await session.flush()


@router.post("/office/templates/{kind}/file")
async def upload_template_file(
    kind: str,
    user: CurrentUser,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    _admin(user)
    row = await session.scalar(select(OfficeTemplate).where(OfficeTemplate.kind == kind))
    content = await file.read()
    if row is None:
        row = OfficeTemplate(kind=kind, name=KINDS.get(kind, kind), filename=file.filename or f"{kind}.docx", content=content)
        session.add(row)
    else:
        row.content = content
        row.filename = file.filename or row.filename
    await session.commit()
    return {"kind": kind, "filename": row.filename}


@router.post("/leads/{lead_id}/office/{kind}")
async def generate_office(lead_id: UUID, kind: str, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> Response:
    await _ensure_templates(session)
    template = await session.scalar(select(OfficeTemplate).where(OfficeTemplate.kind == kind))
    if template is None:
        raise HTTPException(status_code=404, detail="Шаблон не найден")
    lead = await _lead(session, lead_id)
    entity = await default_entity(session, lead)
    quote = await session.scalar(select(ScreenQuote).where(ScreenQuote.lead_id == lead_id, ScreenQuote.is_current.is_(True)))
    totals = quote.result_data["totals"] if quote else {"without_vat": 0, "vat_amount": 0, "with_vat": 0, "prepay_80": 0, "rest_20": 0}
    calc = quote.result_data["calc"] if quote else {"size": [0, 0], "pitch": 0, "resolution": [0, 0], "installation": 0, "bom": []}
    context = {
        "company": entity_context(entity),
        "client": client_context(lead.contact),
        "deal": {
            "title": lead.title,
            "number": quote.number if quote else str(lead.application_number or ""),
            "date": date.today().strftime("%d.%m.%Y"),
            "address": "уточняется",
        },
        "screen": {
            "size": f"{calc['size'][0]}×{calc['size'][1]}" if quote else "—",
            "pitch": calc.get("pitch"),
            "resolution": "×".join(str(item) for item in calc.get("resolution", [])),
            "brightness": "6500" if calc.get("env") == "outdoor" else "800",
        },
        "money": {
            "without_vat": totals["without_vat"],
            "vat": totals["vat_amount"],
            "with_vat": totals["with_vat"],
            "prepay": totals["prepay_80"],
            "rest": totals["rest_20"],
            "installation": calc.get("installation") or 0,
        },
        "purchase": [
            {"name": row["name"], "qty": row["qty"], "cost": row["rub_sum_no_vat"]}
            for row in calc.get("bom", [])
        ],
    }
    docx = render_docx(template.content, context)
    filename = f"Medialive {template.name}.docx"
    return Response(
        content=docx,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{urlquote(filename)}"},
    )


@router.get("/leads/{lead_id}/office/{kind}.pdf")
async def generate_office_pdf(lead_id: UUID, kind: str, user: CurrentUser, session: AsyncSession = Depends(get_session)) -> Response:
    docx_response = await generate_office(lead_id, kind, user, session)
    pdf = docx_to_pdf(docx_response.body, f"Medialive {kind}")
    return Response(content=pdf, media_type="application/pdf")


@router.post("/leads/{lead_id}/boss", status_code=201)
async def ask_boss(lead_id: UUID, payload: BossIn, user: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    lead = await _lead(session, lead_id)
    message = await record_boss_message(session, lead.id, payload.text, author_name=user.full_name)
    quote = await session.scalar(select(ScreenQuote).where(ScreenQuote.lead_id == lead.id, ScreenQuote.is_current.is_(True)))
    settings = get_settings()
    delivered = False
    if settings.boss_webhook_url and settings.boss_webhook_secret:
        import hashlib
        import hmac

        import httpx

        body = json.dumps(
            {
                "text": payload.text,
                "deal_id": str(lead.id),
                "summary": {
                    "title": lead.title,
                    "amount_without_vat": str(lead.amount or ""),
                    "quote": quote.number if quote else None,
                    "economics": quote.result_data.get("economics") if quote else None,
                },
            },
            ensure_ascii=False,
        ).encode()
        secret = settings.boss_webhook_secret.get_secret_value()
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        client_kwargs: dict[str, object] = {"timeout": 15}
        if settings.boss_webhook_proxy:
            client_kwargs["proxy"] = settings.boss_webhook_proxy
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.post(
                    settings.boss_webhook_url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Boss-Signature": signature,
                        "X-Hub-Signature-256": f"sha256={signature}",
                        "Authorization": f"Bearer {secret}",
                    },
                )
                response.raise_for_status()
            delivered = True
        except Exception:
            # The question stays pending so the pull feed can deliver it.
            delivered = False
    await session.commit()
    return {
        "id": str(message.id),
        "status": message.status,
        "delivered": delivered,
        "thinking": True,
        "notice": "Босс ответит в течение пары минут",
    }


@router.get("/leads/{lead_id}/boss")
async def boss_thread(lead_id: UUID, _: CurrentUser, session: AsyncSession = Depends(get_session)) -> dict:
    rows = list(
        await session.scalars(select(BossMessage).where(BossMessage.lead_id == lead_id).order_by(BossMessage.created_at))
    )
    if reconcile_boss_thread(rows):
        await session.commit()
    return {
        "thinking": boss_is_thinking(rows),
        "messages": [
            {
                "id": str(row.id),
                "direction": row.direction,
                "body": row.body,
                "status": row.status,
                "author_name": row.author_name,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }


@router.get("/boss/threads")
async def list_boss_threads(_: CurrentUser, session: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = list(await session.scalars(select(BossMessage).order_by(BossMessage.created_at)))
    by_lead: dict[UUID, list[BossMessage]] = {}
    for row in rows:
        by_lead.setdefault(row.lead_id, []).append(row)
    if not by_lead:
        return []
    leads = {
        lead.id: lead
        for lead in await session.scalars(
            select(Lead).where(Lead.id.in_(list(by_lead.keys()))).options(selectinload(Lead.contact))
        )
    }
    threads = []
    for lead_id, msgs in by_lead.items():
        lead = leads.get(lead_id)
        last_msg = msgs[-1]
        threads.append(
            {
                "lead_id": str(lead_id),
                "lead_title": lead.title if lead else "Сделка",
                "lead_status": lead.status if lead else "",
                "lead_amount": float(lead.amount) if lead and lead.amount is not None else None,
                "contact_name": (lead.contact.company or lead.contact.name) if lead and lead.contact else None,
                "message_count": len(msgs),
                "thinking": boss_is_thinking(msgs),
                "last_message": last_msg.body,
                "last_direction": last_msg.direction,
                "last_at": last_msg.created_at.isoformat() if last_msg.created_at else None,
            }
        )
    threads.sort(key=lambda item: item["last_at"] or "", reverse=True)
    return threads


@router.get("/kp/catalog")
async def catalog_index(user: CurrentUser, q: str = "") -> dict:
    _admin(user)
    return {"summary": catalog_summary(), "items": search_catalog(q) if q else []}


@router.patch("/kp/catalog")
async def catalog_price(payload: PricePatch, user: CurrentUser) -> dict:
    _admin(user)
    try:
        update_price(payload.name, payload.usd)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"name": payload.name, "usd": payload.usd}


@router.post("/kp/catalog/import")
async def catalog_import(
    user: CurrentUser,
    file: UploadFile = File(...),
    rate: float = 0,
    rate_date: str = "",
) -> dict:
    _admin(user)
    payload = await file.read()
    name = (file.filename or "").lower()
    try:
        if name.endswith(".json"):
            return import_json(payload)
        if name.endswith(".xlsx"):
            return import_supplier_xlsx(payload, rate, rate_date or "импорт", filename=file.filename or "price.xlsx")
        raise ValueError("Нужен файл .json или .xlsx")
    except (ValueError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/integrations/dadata/{inn}")
async def dadata_party(inn: str, _: CurrentUser) -> dict:
    settings = get_settings()
    if not settings.dadata_api_key:
        raise HTTPException(status_code=422, detail="DADATA_API_KEY не задан")
    party = await find_party(settings, inn)
    if party is None:
        raise HTTPException(status_code=404, detail="Организация не найдена")
    return party


@router.get("/reports/profit")
async def profit_report(
    _: CurrentUser,
    session: AsyncSession = Depends(get_session),
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    stmt = (
        select(ScreenQuote, Lead.title)
        .join(Lead, Lead.id == ScreenQuote.lead_id)
        .where(ScreenQuote.is_current.is_(True))
        .order_by(ScreenQuote.created_at.desc())
    )
    rows = (await session.execute(stmt)).all()
    filtered = []
    for quote, lead_title in rows:
        q_date = quote.created_at.date() if quote.created_at else None
        if date_from and q_date and q_date < date_from:
            continue
        if date_to and q_date and q_date > date_to:
            continue
        filtered.append((quote, lead_title))
    planned_profit = sum(int(row.profit_rub) for row, _ in filtered)
    planned_revenue = sum(int(row.total_without_vat) for row, _ in filtered)
    planned_purchase = sum(int(row.purchase_rub) for row, _ in filtered)
    return {
        "quotes": len(filtered),
        "planned_revenue_without_vat": planned_revenue,
        "planned_purchase": planned_purchase,
        "planned_profit": planned_profit,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "items": [
            {
                "id": str(row.id),
                "lead_id": str(row.lead_id),
                "lead_title": title,
                "number": row.number,
                "filename": row.filename,
                "total_without_vat": float(row.total_without_vat),
                "total_with_vat": float(row.total_with_vat),
                "purchase_rub": float(row.purchase_rub),
                "profit_rub": float(row.profit_rub),
                "margin_percent": round(float(row.profit_rub) / float(row.total_without_vat) * 100, 1)
                if row.total_without_vat
                else 0,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row, title in filtered
        ],
    }
