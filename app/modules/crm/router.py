import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_session
from app.modules.auth.models import User
from app.modules.auth.router import CurrentUser
from app.modules.calculator.models import EngineeringCalculation
from app.modules.crm.lead_specs.service import (
    merge_lead_specs,
    split_specs_for_response,
    sync_lead_amount_from_specs,
)
from app.modules.crm.models import (
    ActivityType,
    Contact,
    Lead,
    LeadActivity,
    LeadTask,
    TaskStatus,
)
from app.modules.crm.schemas import (
    ActivityCreate,
    ActivityRead,
    AmoImportDeal,
    AmoImportResult,
    CalculationSummary,
    ContactCreate,
    ContactRead,
    ContactUpdate,
    LeadCreate,
    LeadDetail,
    LeadRead,
    LeadTaskCreate,
    LeadTaskRead,
    LeadTaskUpdate,
    LeadUpdate,
)
from app.modules.crm.specs_router import router as specs_router
from app.modules.crm.stages_router import router as stages_router
from app.modules.crm.stages_service import (
    resolve_stage_code,
    stage_codes_terminal,
    validate_stage_code,
)
from app.modules.projects.service import (
    get_project_for_lead,
    lead_ready_for_project,
    maybe_auto_create_project,
)
from app.modules.tasks.service import sync_next_contact_task, utc_now

router = APIRouter(tags=["CRM"])
router.include_router(stages_router)
router.include_router(specs_router)

ACTIVITY_ALIASES = {
    "звонок": "CALL",
    "call": "CALL",
    "сообщение": "MESSAGE",
    "message": "MESSAGE",
    "встреча": "MEETING",
    "meeting": "MEETING",
    "комментарий": "COMMENT",
    "comment": "COMMENT",
}


def _lead_options() -> tuple[object, ...]:
    return (
        selectinload(Lead.contact),
        selectinload(Lead.responsible_user),
    )


def _lead_detail_options() -> tuple[object, ...]:
    return (
        *_lead_options(),
        selectinload(Lead.activities).selectinload(LeadActivity.author),
        selectinload(Lead.tasks).selectinload(LeadTask.author),
        selectinload(Lead.tasks).selectinload(LeadTask.responsible_user),
        selectinload(Lead.tasks).selectinload(LeadTask.contact),
    )


def _normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D+", "", phone)
    if len(digits) == 11 and digits.startswith("8"):
        digits = f"7{digits[1:]}"
    return digits or None


async def _resolve_import_stage(
    session: AsyncSession,
    *,
    amo_status_id: int | None,
    stage: str | None,
) -> tuple[str, bool]:
    try:
        return await resolve_stage_code(
            session,
            amo_status_id=amo_status_id,
            stage=stage,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def _normalize_activity_type(activity_type: str) -> ActivityType:
    try:
        return ActivityType(activity_type)
    except ValueError:
        pass
    normalized = activity_type.strip().casefold()
    try:
        return ActivityType(ACTIVITY_ALIASES.get(normalized, activity_type))
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"Неизвестный тип заметки: {activity_type}",
        ) from error


async def _require_lead(lead_id: UUID, session: AsyncSession) -> Lead:
    lead = await session.scalar(
        select(Lead).where(Lead.id == lead_id).options(*_lead_detail_options())
    )
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    return lead


async def _validate_user(user_id: UUID | None, session: AsyncSession) -> None:
    if user_id and await session.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="Ответственный пользователь не найден")


async def _contact_from_payload(
    payload: LeadCreate | LeadUpdate,
    session: AsyncSession,
) -> UUID | None:
    if payload.contact_id:
        if await session.get(Contact, payload.contact_id) is None:
            raise HTTPException(status_code=404, detail="Контакт не найден")
        return payload.contact_id
    if isinstance(payload, LeadUpdate):
        fields = payload.model_fields_set
        has_contact_fields = any(
            field in fields
            for field in ("contact_name", "contact_phone", "contact_email", "contact_company")
        )
    else:
        has_contact_fields = bool(
            payload.contact_name
            or payload.contact_phone
            or payload.contact_email
            or payload.contact_company
        )
    if not has_contact_fields:
        return None
    contact = Contact(
        name=payload.contact_name or payload.title or "Клиент",
        phone=payload.contact_phone,
        normalized_phone=_normalize_phone(payload.contact_phone),
        email=payload.contact_email,
        company=payload.contact_company,
    )
    session.add(contact)
    await session.flush()
    return contact.id


def _lead_values(payload: LeadCreate | LeadUpdate) -> dict[str, object]:
    excluded = {
        "contact_name",
        "contact_phone",
        "contact_email",
        "contact_company",
    }
    return payload.model_dump(
        exclude=excluded | {"contact_id"},
        exclude_unset=isinstance(payload, LeadUpdate),
    )


async def _lead_detail(
    lead: Lead,
    session: AsyncSession,
    *,
    include_internal: bool = True,
) -> LeadDetail:
    calculations = list(
        await session.scalars(
            select(EngineeringCalculation)
            .where(EngineeringCalculation.lead_id == lead.id)
            .order_by(EngineeringCalculation.created_at.desc())
        )
    )
    project = await get_project_for_lead(session, lead.id)
    return LeadDetail.model_validate(
        {
            **LeadRead.model_validate(lead).model_dump(),
            "specs": split_specs_for_response(lead.specs or {}, include_internal=include_internal),
            "activities": lead.activities,
            "tasks": lead.tasks,
            "calculations": [
                CalculationSummary.model_validate(calculation) for calculation in calculations
            ],
            "project_id": project.id if project else None,
            "ready_for_project": lead_ready_for_project(lead),
        }
    )


@router.get("/contacts", response_model=list[ContactRead])
async def list_contacts(
    query: str | None = Query(default=None, min_length=1),
    session: AsyncSession = Depends(get_session),
) -> list[Contact]:
    statement = select(Contact).order_by(Contact.created_at.desc())
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                Contact.name.ilike(pattern),
                Contact.phone.ilike(pattern),
                Contact.company.ilike(pattern),
                Contact.email.ilike(pattern),
                Contact.inn.ilike(pattern),
            )
        )
    return list(await session.scalars(statement))


@router.post("/contacts", response_model=ContactRead, status_code=status.HTTP_201_CREATED)
async def create_contact(
    payload: ContactCreate,
    session: AsyncSession = Depends(get_session),
) -> Contact:
    values = payload.model_dump()
    values["normalized_phone"] = _normalize_phone(payload.phone)
    contact = Contact(**values)
    session.add(contact)
    await session.commit()
    await session.refresh(contact)
    return contact


@router.patch("/contacts/{contact_id}", response_model=ContactRead)
async def update_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    session: AsyncSession = Depends(get_session),
) -> Contact:
    contact = await session.get(Contact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Контакт не найден")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(contact, field, value)
    if "phone" in payload.model_fields_set:
        contact.normalized_phone = _normalize_phone(payload.phone)
    await session.commit()
    await session.refresh(contact)
    return contact


@router.get(
    "/leads",
    response_model=list[LeadRead],
    summary="Список сделок",
    description=(
        "Фильтр `stage` — код этапа воронки из справочника GET /api/v1/leads/stages "
        "(например NEW_LEAD, PROPOSAL_SENT, CLOSED_WON)."
    ),
)
async def list_leads(
    stage: str | None = Query(
        default=None,
        description="Код этапа воронки (см. GET /api/v1/leads/stages)",
    ),
    responsible_user_id: UUID | None = None,
    overdue: bool = False,
    query: str | None = Query(default=None, min_length=1),
    session: AsyncSession = Depends(get_session),
) -> list[Lead]:
    statement = select(Lead).outerjoin(Contact).options(*_lead_options())
    if stage:
        try:
            stage_code = await validate_stage_code(session, stage)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        statement = statement.where(Lead.status == stage_code)
    if responsible_user_id:
        statement = statement.where(Lead.responsible_user_id == responsible_user_id)
    if overdue:
        terminal = await stage_codes_terminal(session)
        statement = statement.where(
            Lead.next_contact_at.is_not(None),
            Lead.next_contact_at < datetime.now(UTC),
            Lead.status.not_in(terminal),
        )
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                Lead.title.ilike(pattern),
                Contact.phone.ilike(pattern),
                Contact.company.ilike(pattern),
            )
        )
    result = await session.scalars(statement.order_by(Lead.created_at.desc()))
    return list(result)


@router.post("/leads", response_model=LeadRead, status_code=status.HTTP_201_CREATED)
async def create_lead(
    payload: LeadCreate,
    actor: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> Lead:
    await _validate_user(payload.responsible_user_id, session)
    try:
        await validate_stage_code(session, payload.status)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    contact_id = await _contact_from_payload(payload, session)
    values = _lead_values(payload)
    specs = values.pop("specs", None)
    lead = Lead(**values, contact_id=contact_id)
    if specs:
        lead.specs = await merge_lead_specs(
            session,
            {},
            specs if isinstance(specs, dict) else {},
        )
        sync_lead_amount_from_specs(lead)
    session.add(lead)
    await session.flush()
    if lead.application_number is None:
        from app.modules.kp.numbering import allocate_application_number

        lead.application_number = await allocate_application_number(session)
    await sync_next_contact_task(lead, actor.id, session)
    await maybe_auto_create_project(session, lead)
    await session.commit()
    return await session.scalar(select(Lead).where(Lead.id == lead.id).options(*_lead_options()))


@router.get("/leads/lookup", response_model=list[LeadRead])
async def lookup_leads(
    amo_id: str | None = Query(default=None, min_length=1),
    phone: str | None = Query(default=None, min_length=1),
    radist_chat_id: str | None = Query(default=None, min_length=1),
    telegram: str | None = Query(default=None, min_length=1),
    vk: str | None = Query(default=None, min_length=1),
    session: AsyncSession = Depends(get_session),
) -> list[Lead]:
    if not any((amo_id, phone, radist_chat_id, telegram, vk)):
        raise HTTPException(
            status_code=422,
            detail="Укажите amo_id, phone, radist_chat_id, telegram или vk",
        )
    statement = select(Lead).outerjoin(Contact).options(*_lead_options())
    filters = []
    if amo_id:
        filters.append(Lead.amo_id == amo_id)
    if phone:
        normalized_phone = _normalize_phone(phone)
        filters.append(
            or_(Contact.phone == phone, Contact.normalized_phone == normalized_phone)
        )
    if radist_chat_id:
        filters.append(Contact.radist_chat_id == radist_chat_id)
    if telegram:
        filters.append(Contact.telegram == telegram)
    if vk:
        filters.append(Contact.vk == vk)
    result = await session.scalars(statement.where(or_(*filters)).order_by(Lead.created_at.desc()))
    return list(result)


@router.get(
    "/leads/{lead_id}",
    response_model=LeadDetail,
    summary="Карточка сделки",
    description=(
        "Возвращает сделку со specs (секции LED-карточки). "
        "Справочник полей: GET /api/v1/leads/spec-schema. "
        "Лента: GET /api/v1/leads/{id}/timeline."
    ),
)
async def get_lead(
    lead_id: UUID,
    actor: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> LeadDetail:
    lead = await _require_lead(lead_id, session)
    return await _lead_detail(lead, session, include_internal=True)


@router.patch(
    "/leads/{lead_id}",
    response_model=LeadDetail,
    summary="Обновить сделку и specs",
    description=(
        "Частичный PATCH; `specs` мержится по секциям. "
        "Схема полей: GET /api/v1/leads/spec-schema."
    ),
)
async def update_lead(
    lead_id: UUID,
    payload: LeadUpdate,
    actor: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> Lead:
    lead = await _require_lead(lead_id, session)
    await _validate_user(payload.responsible_user_id, session)
    previous_status = lead.status
    if payload.status is not None:
        try:
            await validate_stage_code(session, payload.status)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    values = _lead_values(payload)
    if payload.specs is not None:
        lead.specs = await merge_lead_specs(session, lead.specs, dict(payload.specs))
        sync_lead_amount_from_specs(lead)
        values.pop("specs", None)
    for field, value in values.items():
        setattr(lead, field, value)
    if payload.status is not None and payload.status != previous_status:
        session.add(
            LeadActivity(
                lead_id=lead.id,
                type=ActivityType.COMMENT,
                body=f"[stage] {previous_status} → {payload.status}",
                author_id=actor.id,
                occurred_at=datetime.now(UTC),
            )
        )
    if payload.contact_id or any(
        field in payload.model_fields_set
        for field in ("contact_name", "contact_phone", "contact_email", "contact_company")
    ):
        lead.contact_id = await _contact_from_payload(payload, session)
    await sync_next_contact_task(lead, actor.id, session)
    await maybe_auto_create_project(session, lead)
    await session.commit()
    lead = await _require_lead(lead_id, session)
    return await _lead_detail(lead, session, include_internal=True)


@router.post("/leads/{lead_id}/create-project", status_code=status.HTTP_201_CREATED)
async def create_project_for_lead(
    lead_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    from app.modules.projects.service import create_project_from_lead

    lead = await _require_lead(lead_id, session)
    try:
        project = await create_project_from_lead(session, lead)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    await session.commit()
    return {"project_id": str(project.id)}


@router.post(
    "/leads/{lead_id}/activities",
    response_model=ActivityRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_activity(
    lead_id: UUID,
    payload: ActivityCreate,
    actor: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> LeadActivity:
    await _require_lead(lead_id, session)
    activity = LeadActivity(
        lead_id=lead_id,
        type=payload.type,
        body=payload.body,
        author_id=actor.id,
        **({"occurred_at": payload.occurred_at} if payload.occurred_at else {}),
    )
    session.add(activity)
    await session.commit()
    return await session.scalar(
        select(LeadActivity)
        .where(LeadActivity.id == activity.id)
        .options(selectinload(LeadActivity.author))
    )


@router.post(
    "/leads/{lead_id}/tasks",
    response_model=LeadTaskRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    lead_id: UUID,
    payload: LeadTaskCreate,
    actor: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> LeadTask:
    lead = await _require_lead(lead_id, session)
    task = LeadTask(
        lead_id=lead_id,
        contact_id=lead.contact_id,
        title=payload.title,
        due_at=payload.due_at,
        status=TaskStatus.TODO,
        priority=payload.priority,
        is_completed=False,
        responsible_user_id=payload.responsible_user_id or actor.id,
        author_id=actor.id,
        kind="manual",
    )
    session.add(task)
    await session.commit()
    return await session.scalar(
        select(LeadTask)
        .where(LeadTask.id == task.id)
        .options(
            selectinload(LeadTask.author),
            selectinload(LeadTask.responsible_user),
            selectinload(LeadTask.contact),
        )
    )


@router.patch("/leads/{lead_id}/tasks/{task_id}", response_model=LeadTaskRead)
async def update_task(
    lead_id: UUID,
    task_id: UUID,
    payload: LeadTaskUpdate,
    session: AsyncSession = Depends(get_session),
) -> LeadTask:
    task = await session.scalar(
        select(LeadTask)
        .where(LeadTask.id == task_id, LeadTask.lead_id == lead_id)
        .options(
            selectinload(LeadTask.author),
            selectinload(LeadTask.responsible_user),
            selectinload(LeadTask.contact),
        )
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    updates = payload.model_dump(exclude_unset=True)
    if "is_completed" in updates:
        task.is_completed = updates.pop("is_completed")
        task.status = TaskStatus.DONE if task.is_completed else TaskStatus.TODO
        task.completed_at = utc_now() if task.is_completed else None
    if updates.get("status") is TaskStatus.DONE:
        task.is_completed = True
        task.completed_at = utc_now()
    for field, value in updates.items():
        setattr(task, field, value)
    await session.commit()
    await session.refresh(task)
    return task


@router.post("/imports/amo/deals", response_model=AmoImportResult)
async def import_amo_deals(
    payload: list[AmoImportDeal],
    actor: CurrentUser,
    dry_run: bool = False,
    session: AsyncSession = Depends(get_session),
) -> AmoImportResult:
    created = 0
    updated = 0
    notes_created = 0
    empty_stage_flagged = 0
    lead_ids: list[UUID] = []

    for item in payload:
        amo_id = str(item.amo_id) if item.amo_id is not None else None
        radist_chat_id = (
            str(item.contact.radist_chat_id) if item.contact.radist_chat_id is not None else None
        )
        normalized_phone = _normalize_phone(item.contact.phone)
        contact = None
        if radist_chat_id:
            contact = await session.scalar(
                select(Contact).where(Contact.radist_chat_id == radist_chat_id)
            )
        if contact is None and normalized_phone:
            contact = await session.scalar(
                select(Contact).where(Contact.normalized_phone == normalized_phone)
            )
        if contact is None and item.contact.email:
            contact = await session.scalar(
                select(Contact).where(Contact.email == item.contact.email)
            )
        if contact is None:
            contact = Contact(
                name=item.contact.name or item.title,
                phone=item.contact.phone,
                normalized_phone=normalized_phone,
                email=item.contact.email,
                company=item.contact.company,
                telegram=item.contact.telegram,
                vk=item.contact.vk,
                radist_chat_id=radist_chat_id,
            )
            session.add(contact)
            await session.flush()
        else:
            contact.name = item.contact.name or contact.name or item.title
            contact.phone = item.contact.phone
            contact.normalized_phone = normalized_phone
            contact.email = item.contact.email
            contact.company = item.contact.company
            contact.telegram = item.contact.telegram
            contact.vk = item.contact.vk
            contact.radist_chat_id = radist_chat_id

        lead = None
        if amo_id:
            lead = await session.scalar(
                select(Lead).where(Lead.amo_id == amo_id).options(*_lead_detail_options())
            )
        if lead is None and not amo_id:
            fallback_filters = []
            if radist_chat_id:
                fallback_filters.append(Contact.radist_chat_id == radist_chat_id)
            if normalized_phone:
                fallback_filters.append(Contact.normalized_phone == normalized_phone)
            if fallback_filters:
                lead = await session.scalar(
                    select(Lead)
                    .join(Contact)
                    .where(or_(*fallback_filters))
                    .options(*_lead_detail_options())
                )
        stage, empty_stage = await _resolve_import_stage(
            session,
            amo_status_id=item.amo_status_id,
            stage=item.stage,
        )
        if empty_stage:
            empty_stage_flagged += 1
        lead_values = {
            "amo_id": amo_id,
            "title": item.title,
            "status": stage,
            "amount": item.amount,
            "source": item.source or "amoCRM",
            "contact_id": contact.id,
        }
        if lead is None:
            lead = Lead(**lead_values)
            if item.created_at:
                lead.created_at = item.created_at
            session.add(lead)
            await session.flush()
            created += 1
        else:
            for field, value in lead_values.items():
                setattr(lead, field, value)
            updated += 1
        if lead.application_number is None:
            from app.modules.kp.numbering import allocate_application_number

            lead.application_number = await allocate_application_number(session)
        if empty_stage:
            flags = set((lead.parsed_data or {}).get("import_flags", []))
            flags.add("empty_stage_mapped_to_qualification")
            lead.parsed_data = {**(lead.parsed_data or {}), "import_flags": sorted(flags)}

        for note in item.notes:
            note_type = _normalize_activity_type(note.type)
            body = f"{note.author}: {note.text}" if note.author else note.text
            duplicate_query = select(LeadActivity.id).where(
                LeadActivity.lead_id == lead.id,
                LeadActivity.type == note_type,
                LeadActivity.body == body,
            )
            if note.created_at:
                duplicate_query = duplicate_query.where(LeadActivity.occurred_at == note.created_at)
            duplicate = await session.scalar(duplicate_query)
            if duplicate:
                continue
            session.add(
                LeadActivity(
                    lead_id=lead.id,
                    type=note_type,
                    body=body,
                    author_id=actor.id,
                    **({"occurred_at": note.created_at} if note.created_at else {}),
                )
            )
            notes_created += 1
        lead_ids.append(lead.id)

    if dry_run:
        await session.rollback()
    else:
        await session.commit()
    return AmoImportResult(
        created=created,
        updated=updated,
        notes_created=notes_created,
        empty_stage_flagged=empty_stage_flagged,
        dry_run=dry_run,
        lead_ids=lead_ids,
    )


@router.get("/contacts/{contact_id}/leads", response_model=list[LeadRead])
async def contact_leads(
    contact_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[Lead]:
    contact = await session.get(Contact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Контакт не найден")
    stmt = (
        select(Lead)
        .where(Lead.contact_id == contact_id)
        .options(*_lead_options())
        .order_by(Lead.created_at.desc())
    )
    return list(await session.scalars(stmt))


@router.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(
    contact_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    from sqlalchemy import update

    from app.modules.inbox.models import InboxConversation

    contact = await session.get(Contact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Контакт не найден")
    await session.execute(update(Lead).where(Lead.contact_id == contact_id).values(contact_id=None))
    await session.execute(
        update(LeadTask).where(LeadTask.contact_id == contact_id).values(contact_id=None)
    )
    await session.execute(
        update(InboxConversation)
        .where(InboxConversation.contact_id == contact_id)
        .values(contact_id=None)
    )
    await session.delete(contact)
    await session.commit()


@router.delete("/leads/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(
    lead_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    from sqlalchemy import delete, update

    from app.modules.calculator.models import EngineeringCalculation
    from app.modules.documents.models import GeneratedDocument
    from app.modules.inbox.models import InboxConversation
    from app.modules.installations.models import InstallationJob
    from app.modules.kp.models import (
        BossMessage,
        PurchaseLine,
        PurchaseOrder,
        QuoteDispatch,
        RentalBooking,
        ScreenQuote,
    )
    from app.modules.projects.models import Project

    lead = await session.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    await session.execute(delete(LeadActivity).where(LeadActivity.lead_id == lead_id))
    await session.execute(delete(LeadTask).where(LeadTask.lead_id == lead_id))
    await session.execute(delete(BossMessage).where(BossMessage.lead_id == lead_id))
    await session.execute(delete(QuoteDispatch).where(QuoteDispatch.lead_id == lead_id))
    order_ids = list(
        await session.scalars(select(PurchaseOrder.id).where(PurchaseOrder.lead_id == lead_id))
    )
    if order_ids:
        await session.execute(delete(PurchaseLine).where(PurchaseLine.order_id.in_(order_ids)))
        await session.execute(delete(PurchaseOrder).where(PurchaseOrder.id.in_(order_ids)))
    await session.execute(delete(RentalBooking).where(RentalBooking.lead_id == lead_id))
    await session.execute(delete(ScreenQuote).where(ScreenQuote.lead_id == lead_id))
    await session.execute(
        update(EngineeringCalculation)
        .where(EngineeringCalculation.lead_id == lead_id)
        .values(lead_id=None)
    )
    await session.execute(
        update(GeneratedDocument).where(GeneratedDocument.lead_id == lead_id).values(lead_id=None)
    )
    await session.execute(
        update(InboxConversation).where(InboxConversation.lead_id == lead_id).values(lead_id=None)
    )
    await session.execute(
        update(InstallationJob).where(InstallationJob.lead_id == lead_id).values(lead_id=None)
    )
    await session.execute(update(Project).where(Project.lead_id == lead_id).values(lead_id=None))
    await session.delete(lead)
    await session.commit()


@router.get("/crm/overview")
async def crm_overview(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    from app.modules.crm.stages_service import list_stages_ordered
    from app.modules.inbox.models import InboxConversation
    from app.modules.installations.models import InstallationJob, InstallationStatus
    from app.modules.inventory.models import SKU
    from app.modules.kp.models import ScreenQuote
    from app.modules.projects.models import Project, ProjectStatus

    stages = await list_stages_ordered(session)
    leads = list(await session.scalars(select(Lead).options(*_lead_options())))
    now = datetime.now(UTC)

    won_codes = {s.code for s in stages if s.is_won}
    lost_codes = {s.code for s in stages if s.is_lost}
    terminal_codes = won_codes | lost_codes

    open_leads = [lead for lead in leads if lead.status not in terminal_codes]
    won_leads = [lead for lead in leads if lead.status in won_codes]
    overdue_leads = [
        lead
        for lead in open_leads
        if lead.next_contact_at is not None
        and (
            lead.next_contact_at
            if lead.next_contact_at.tzinfo is not None
            else lead.next_contact_at.replace(tzinfo=UTC)
        )
        < now
    ]

    stage_buckets = []
    zero = Decimal("0")
    for st in stages:
        st_leads = [lead for lead in leads if lead.status == st.code]
        st_amount = sum((lead.amount or zero for lead in st_leads), zero)
        stage_buckets.append(
            {
                "code": st.code,
                "name": st.name,
                "is_won": st.is_won,
                "is_lost": st.is_lost,
                "count": len(st_leads),
                "amount": float(st_amount),
            }
        )

    managers: dict[str, dict[str, Any]] = {}
    for lead in leads:
        key = str(lead.responsible_user_id) if lead.responsible_user_id else "unassigned"
        name = lead.responsible_user.full_name if lead.responsible_user else "Без ответственного"
        row = managers.setdefault(
            key, {"user_id": key, "name": name, "open_count": 0, "pipeline": 0.0, "won": 0.0}
        )
        amt = float(lead.amount or 0)
        if lead.status in won_codes:
            row["won"] += amt
        elif lead.status not in lost_codes:
            row["open_count"] += 1
            row["pipeline"] += amt

    projects = list(await session.scalars(select(Project)))
    active_projects = [p for p in projects if p.status != ProjectStatus.COMPLETED]
    skus = list(await session.scalars(select(SKU)))
    low_stock_count = sum(
        1 for s in skus if (s.quantity_on_hand - s.quantity_reserved) <= s.minimum_stock
    )
    conversations = list(await session.scalars(select(InboxConversation)))
    unread_messages = sum(c.unread_count or 0 for c in conversations)
    upcoming_jobs = list(
        await session.scalars(
            select(InstallationJob).where(InstallationJob.status != InstallationStatus.COMPLETED)
        )
    )
    quotes = list(
        await session.scalars(select(ScreenQuote).where(ScreenQuote.is_current.is_(True)))
    )

    return {
        "total_deals": len(leads),
        "open_deals": len(open_leads),
        "won_deals": len(won_leads),
        "overdue_deals": len(overdue_leads),
        "pipeline_amount": float(sum((lead.amount or zero for lead in open_leads), zero)),
        "won_amount": float(sum((lead.amount or zero for lead in won_leads), zero)),
        "planned_profit": float(sum((q.profit_rub or zero for q in quotes), zero)),
        "active_projects": len(active_projects),
        "low_stock_skus": low_stock_count,
        "unread_messages": unread_messages,
        "active_installations": len(upcoming_jobs),
        "funnel": stage_buckets,
        "managers": sorted(managers.values(), key=lambda m: m["pipeline"] + m["won"], reverse=True),
    }
