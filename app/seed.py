"""Create the administrator from the environment and load Medialive reference data.

Demo rows use a fictional counterparty. Real client files are not imported.
"""

import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import session_factory
from app.core.security import hash_password
from app.modules.auth.models import User, UserRole
from app.modules.crm.models import Contact, Lead
from app.modules.kp.models import OfficeTemplate
from app.modules.kp.numbering import allocate_application_number
from app.modules.kp.service import ensure_legal_entities
from app.office.blanks import KINDS, blank_bytes


async def seed() -> None:
    settings = get_settings()
    async with session_factory() as session:
        await ensure_legal_entities(session)
        existing_kinds = {row for row in await session.scalars(select(OfficeTemplate.kind))}
        for kind, title in KINDS.items():
            if kind not in existing_kinds:
                session.add(
                    OfficeTemplate(kind=kind, name=title, filename=f"{kind}.docx", content=blank_bytes(kind))
                )
        if settings.admin_email and settings.admin_password:
            email = settings.admin_email.casefold()
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                session.add(
                    User(
                        email=email,
                        full_name=settings.admin_full_name,
                        password_hash=hash_password(settings.admin_password.get_secret_value()),
                        role=UserRole.ADMIN,
                    )
                )
        if settings.seed_demo:
            demo = await session.scalar(select(Contact).where(Contact.inn == "7700000000"))
            if demo is None:
                contact = Contact(
                    name="Иван Пример",
                    company="ООО «Северная витрина»",
                    inn="7700000000",
                    phone="+79990000000",
                    email="demo@example.com",
                )
                session.add(contact)
                await session.flush()
                lead = Lead(title="Демо: экран 3840×2080", status="NEW_LEAD", contact_id=contact.id)
                lead.application_number = await allocate_application_number(session)
                session.add(lead)
        await session.commit()


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
