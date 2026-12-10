from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.kp.engine import (
    build_quote_items,
    calculate_hardware,
    internal_economics,
    kp_type,
    parse_pitch,
    pitch_for_distance,
    quote_totals,
)
from app.kp.message import build_cover_text, looks_like_recent_chat
from app.kp.render import commercial_document, render_kp_pdf
from app.modules.crm.lead_specs.service import sync_lead_amount_from_specs
from app.modules.crm.models import Contact, Lead
from app.modules.inbox.models import InboxConversation, InboxMessage
from app.modules.kp.models import (
    BossMessage,
    LegalEntity,
    PurchaseLine,
    PurchaseOrder,
    RentalBooking,
    ScreenQuote,
)
from app.modules.kp.numbering import allocate_application_number, quote_number
from app.modules.projects.models import Project, ProjectStatus, ProjectTask
from app.modules.projects.service import DEFAULT_TASKS, get_project_for_lead

COMPANY_SEED = (
    {
        "code": "ooo",
        "name": "ООО «МЕДИАЛАЙВ»",
        "full_name": "Общество с ограниченной ответственностью «МЕДИАЛАЙВ»",
        "inn": "9714076643",
        "kpp": "771401001",
        "ogrn": "1257700258144",
        "address": "127287, г. Москва, ул. 1-я Хуторская, д. 5А",
        "bank_name": "АО «ТБанк»",
        "bank_account": "40702810310001927205",
        "bank_corr_account": "30101810145250000974",
        "bik": "044525974",
        "phone": "+7 926 335 39 35",
        "email": "info@medialive.ru",
        "director_name": "Вечер Алена Юрьевна",
        "director_title": "Генеральный директор",
        "edo": "2BM-9714076643-771401001-202507240807175620445",
        "is_default": True,
    },
    {
        "code": "ip",
        "name": "ИП Вечер А.Ю.",
        "full_name": "Индивидуальный предприниматель Вечер Алёна Юрьевна",
        "inn": "773397523604",
        "kpp": None,
        "ogrn": "324774600112950",
        "address": "123423, г. Москва, Химкинский бульвар, д. 14, к. 2, кв. 49",
        "bank_name": "ПАО «СБЕРБАНК»",
        "bank_account": "40802810038000439207",
        "bank_corr_account": "30101810400000000225",
        "bik": "044525225",
        "phone": "+7 926 335 39 35",
        "email": "info@medialive.ru",
        "director_name": "Вечер Алёна Юрьевна",
        "director_title": "Индивидуальный предприниматель",
        "edo": None,
        "is_default": False,
    },
)


async def ensure_legal_entities(session: AsyncSession) -> None:
    existing = await session.scalar(select(LegalEntity.id).limit(1))
    if existing:
        return
    for row in COMPANY_SEED:
        session.add(LegalEntity(**row))
    await session.flush()


def resolve_pitch(raw_pitch: str | float | None, distance: float | None, env: str, placement: str) -> tuple[float, list[str]]:
    flags: list[str] = []
    pitch = parse_pitch(raw_pitch) if raw_pitch not in (None, "") else None
    if pitch is None and distance is not None:
        pitch = pitch_for_distance("outdoor" if env == "outdoor" or placement == "facade" else "indoor", distance)
        flags.append(f"шаг выбран по дистанции просмотра: P{pitch:g}")
    if pitch is None:
        raise ValueError("укажите шаг пикселя или дистанцию просмотра")
    if placement in {"facade", "outdoor"} and distance is not None and distance >= 10 and pitch < 5:
        flags.append(f"дистанция {distance:g} м для фасада неправдоподобна при P{pitch:g}, считаем P5")
        pitch = 5.0
    return pitch, flags


async def build_calculation(payload: dict) -> dict:
    env = payload.get("env") or "indoor"
    placement = payload.get("placement") or "wall"
    pitch, flags = resolve_pitch(payload.get("pitch"), payload.get("viewing_distance_m"), env, placement)
    calc = calculate_hardware(
        int(payload["width_mm"]),
        int(payload["height_mm"]),
        pitch,
        env=env,
        placement=placement,
        hz=int(payload.get("hz") or 3840),
        rate=float(payload["rate"]),
        screen_count=int(payload.get("screen_count") or 1),
        needs_installation=bool(payload.get("needs_installation", True)),
        install_override=payload.get("install_override"),
        frame_override=payload.get("frame_override"),
        delivery_override=payload.get("delivery_override"),
        use_chef=bool(payload.get("use_chef")),
        module=payload.get("module") or None,
        construction=payload.get("construction") or None,
        video_inputs=int(payload.get("video_inputs") or 1),
    )
    calc["flags"] = flags + calc["flags"]
    items = build_quote_items(calc)
    totals = quote_totals(items)
    economics = internal_economics(
        calc,
        totals,
        contractors=int(payload.get("contractors_rub") or 0),
        other=int(payload.get("other_expenses_rub") or 0),
    )
    document = commercial_document(calc, items, number="", issued=date.today())
    return {
        "calc": calc,
        "items": items,
        "totals": totals,
        "economics": economics,
        "kp_document": document,
    }


async def save_quote(session: AsyncSession, lead: Lead, payload: dict, issued: date | None = None) -> ScreenQuote:
    if lead.application_number is None:
        lead.application_number = await allocate_application_number(session)
    built = await build_calculation(payload)
    issued_on = issued or date.today()
    number = quote_number(lead.application_number, issued_on)
    previous = list(
        await session.scalars(select(ScreenQuote).where(ScreenQuote.lead_id == lead.id, ScreenQuote.is_current.is_(True)))
    )
    version = 1 + max((item.version for item in previous), default=0)
    for item in previous:
        item.is_current = False
    calc = built["calc"]
    totals = built["totals"]
    kind = kp_type(calc["placement"], calc["env"])
    from app.kp.engine import kp_file_name

    filename = kp_file_name(calc["size"][0], calc["size"][1], calc["pitch"], kind)
    valid = (issued_on + timedelta(days=14)).strftime("%d.%m.%Y")
    document = built["kp_document"]
    document["kp"]["number"] = number
    document["kp"]["date"] = issued_on.strftime("%d.%m.%Y")
    document["kp"]["valid_until"] = valid
    from app.kp.engine import default_terms

    document["terms"] = default_terms(valid)
    quote = ScreenQuote(
        lead_id=lead.id,
        version=version,
        is_current=True,
        number=number,
        filename=filename,
        input_data=payload,
        result_data=built,
        total_without_vat=Decimal(totals["without_vat"]),
        total_with_vat=Decimal(totals["with_vat"]),
        purchase_rub=Decimal(built["economics"]["purchase_rub"]),
        profit_rub=Decimal(built["economics"]["profit_rub"]),
    )
    session.add(quote)
    specs = dict(lead.specs or {})
    internal = dict(specs.get("internal") or {})
    internal["quote_without_vat_rub"] = totals["without_vat"]
    internal["purchase_cost_rub"] = built["economics"]["purchase_rub"]
    specs["internal"] = internal
    lead.specs = specs
    lead.amount = Decimal(totals["without_vat"])
    sync_lead_amount_from_specs(lead)
    await session.flush()
    return quote


def pdf_for_quote(quote: ScreenQuote, *, customer: str = "") -> bytes:
    document = dict(quote.result_data["kp_document"])
    document["kp"] = dict(document["kp"])
    if customer:
        document["kp"]["for_client"] = customer
    return render_kp_pdf(document)


def cover_for_quote(quote: ScreenQuote, *, client_name: str | None, manager: str, recent: bool) -> str:
    calc = quote.result_data["calc"]
    return build_cover_text(
        client_name=client_name,
        manager_name=manager,
        width_mm=calc["size"][0],
        height_mm=calc["size"][1],
        pitch=calc["pitch"],
        placement=calc["placement"],
        env=calc["env"],
        includes_frame=bool(calc["frame"]),
        includes_installation=bool(calc["installation"]),
        installation_name=calc["installation_name"],
        includes_delivery=bool(calc["delivery"]),
        recent_chat=recent,
    )


def moscow_is_late(moment: datetime | None = None) -> bool:
    current = moment or datetime.now(ZoneInfo("Europe/Moscow"))
    if current.tzinfo is None:
        current = current.replace(tzinfo=ZoneInfo("Europe/Moscow"))
    return current.astimezone(ZoneInfo("Europe/Moscow")).hour >= 20


async def recent_dialog(session: AsyncSession, lead_id: UUID) -> bool:
    since = datetime.now(UTC) - timedelta(days=7)
    conversation_ids = list(
        await session.scalars(select(InboxConversation.id).where(InboxConversation.lead_id == lead_id))
    )
    if not conversation_ids:
        return False
    message = await session.scalar(
        select(InboxMessage.id).where(
            InboxMessage.conversation_id.in_(conversation_ids),
            InboxMessage.created_at >= since,
        )
    )
    return looks_like_recent_chat([], incoming_exists=bool(message))


async def create_purchase(session: AsyncSession, quote: ScreenQuote) -> PurchaseOrder:
    order = PurchaseOrder(
        lead_id=quote.lead_id,
        quote_id=quote.id,
        number=f"ЗК-{quote.number}",
        total_rub=quote.purchase_rub,
    )
    session.add(order)
    await session.flush()
    for row in quote.result_data["calc"]["bom"]:
        if "16 pin" in row["name"].lower() or "бп–модул" in row["name"].lower():
            continue
        session.add(
            PurchaseLine(
                order_id=order.id,
                name=row["name"],
                quantity=Decimal(str(row["qty"])),
                unit_cost_rub=Decimal(str(row["rub_unit_no_vat"])),
                total_rub=Decimal(str(row["rub_sum_no_vat"])),
            )
        )
    return order


async def create_project_from_quote(session: AsyncSession, lead: Lead, quote: ScreenQuote) -> Project:
    existing = await get_project_for_lead(session, lead.id)
    if existing:
        return existing
    calc = quote.result_data["calc"]
    project = Project(
        name=lead.title,
        lead_id=lead.id,
        status=ProjectStatus.PLANNING,
        amount=quote.total_without_vat,
        specs={"screen": calc, "quote_id": str(quote.id)},
    )
    project.tasks = [ProjectTask(title=title) for title in DEFAULT_TASKS]
    session.add(project)
    await session.flush()
    if calc["placement"] == "rental":
        session.add(
            RentalBooking(
                lead_id=lead.id,
                quote_id=quote.id,
                sku_code="RENT-CAB-500x1000",
                quantity=Decimal(calc["screen_count"]),
                status="reserved",
            )
        )
    return project


async def default_entity(session: AsyncSession, lead: Lead) -> LegalEntity:
    await ensure_legal_entities(session)
    if lead.legal_entity_id:
        entity = await session.get(LegalEntity, lead.legal_entity_id)
        if entity:
            return entity
    entity = await session.scalar(select(LegalEntity).where(LegalEntity.is_default.is_(True)))
    if entity is None:
        entity = await session.scalar(select(LegalEntity).limit(1))
    assert entity is not None
    return entity


def entity_context(entity: LegalEntity) -> dict:
    short = "А. Ю. Вечер"
    return {
        "name": entity.name,
        "full_name": entity.full_name,
        "inn": entity.inn,
        "kpp": entity.kpp or "—",
        "ogrn": entity.ogrn or "—",
        "address": entity.address or "",
        "bank_name": entity.bank_name or "",
        "bank_account": entity.bank_account or "",
        "bik": entity.bik or "",
        "phone": entity.phone or "",
        "email": entity.email or "",
        "director_name": entity.director_name or "",
        "director_title": entity.director_title or "",
        "director_short": short,
    }


def client_context(contact: Contact | None) -> dict:
    if contact is None:
        return {
            "full_name": "Заказчик",
            "inn": "—",
            "address": "—",
            "signer": "",
        }
    return {
        "full_name": contact.company or contact.name,
        "inn": contact.inn or "—",
        "address": contact.legal_address or "—",
        "signer": contact.name,
    }


async def record_boss_message(
    session: AsyncSession,
    lead_id: UUID,
    body: str,
    *,
    author_name: str | None = None,
) -> BossMessage:
    message = BossMessage(
        lead_id=lead_id,
        direction="user",
        body=body,
        status="pending",
        author_name=author_name,
    )
    session.add(message)
    await session.flush()
    return message


def reconcile_boss_thread(messages: list[BossMessage]) -> bool:
    """A question is answered once a later Boss reply exists in the same thread."""
    ordered = sorted(messages, key=lambda item: (item.created_at, str(item.id)))
    changed = False
    for index, message in enumerate(ordered):
        if message.direction != "user" or message.status == "answered":
            continue
        stamp = (message.created_at, str(message.id))
        has_reply = any(
            other.direction == "boss" and (other.created_at, str(other.id)) > stamp
            for other in ordered[index + 1 :]
        )
        if has_reply:
            message.status = "answered"
            changed = True
    return changed


def boss_is_thinking(messages: list[BossMessage]) -> bool:
    return any(item.direction == "user" and item.status in {"pending", "failed"} for item in messages)
