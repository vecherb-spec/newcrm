
from app.integrations.mail import parse_raw_email, thread_key
from app.integrations.marquiz import parse_marquiz
from app.phones import normalize_phone
from app.services.finance import VAT


def test_marquiz_parser_extracts_phone_and_size() -> None:
    text = """Новая заявка Marquiz
Имя: Анна
Телефон: +7 (926) 111-22-33
Email: anna@example.ru
Город: Казань
Размер: 3840x2080
"""
    parsed = parse_marquiz(text)
    assert parsed.phone == "79261112233"
    assert parsed.email == "anna@example.ru"
    assert parsed.width_mm == 3840
    assert parsed.height_mm == 2080
    assert parsed.name == "Анна"


def test_phone_normalization() -> None:
    assert normalize_phone("8 926 111-22-33") == "79261112233"
    assert normalize_phone("+7 926 111 22 33") == "79261112233"


def test_email_thread_uses_references() -> None:
    raw = b"""From: Client <client@example.ru>\r
To: info@medialive.ru\r
Subject: Re: KP\r
Message-ID: <child@example.ru>\r
In-Reply-To: <parent@example.ru>\r
References: <root@example.ru> <parent@example.ru>\r
Date: Fri, 19 Dec 2026 10:00:00 +0000\r
\r
Hello
"""
    parsed = parse_raw_email(raw)
    assert parsed["message_id"] == "<child@example.ru>"
    assert thread_key(parsed) == "<root@example.ru>"


def test_vat_constant() -> None:
    assert str(VAT) == "0.22"
