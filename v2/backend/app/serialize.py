from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


def jsonable(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    return value


def deal_card(deal, company=None, contact=None) -> dict:
    company = company or deal.company
    contact = contact or deal.contact
    return {
        "id": str(deal.id),
        "title": deal.title,
        "stage_code": deal.stage_code,
        "source": deal.source,
        "amount": float(deal.amount) if deal.amount is not None else None,
        "env": deal.env,
        "placement": deal.placement,
        "construction": deal.construction,
        "pitch": float(deal.pitch) if deal.pitch is not None else None,
        "width_mm": deal.width_mm,
        "height_mm": deal.height_mm,
        "installation": deal.installation,
        "max_chat_id": deal.max_chat_id,
        "telegram_chat_id": deal.telegram_chat_id,
        "kind": getattr(deal, "kind", "deal"),
        "lead_status": getattr(deal, "lead_status", "new"),
        "followup_needed": deal.followup_needed,
        "followup_reason": deal.followup_reason,
        "next_contact_at": deal.next_contact_at.isoformat() if deal.next_contact_at else None,
        "updated_at": deal.updated_at.isoformat() if deal.updated_at else None,
        "company": None
        if company is None
        else {
            "id": str(company.id),
            "name": company.name,
            "inn": company.inn,
            "kpp": company.kpp,
            "ogrn": company.ogrn,
            "legal_address": company.legal_address,
            "bank_name": company.bank_name,
            "bank_bik": company.bank_bik,
            "bank_account": company.bank_account,
            "phone": company.phone,
            "email": company.email,
        },
        "contact": None
        if contact is None
        else {
            "id": str(contact.id),
            "name": contact.name,
            "phone": contact.phone,
            "email": contact.email,
            "telegram": contact.telegram,
            "max_id": contact.max_id,
        },
    }
