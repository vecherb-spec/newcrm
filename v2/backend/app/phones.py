import re

PHONE_RE = re.compile(r"\d+")


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(PHONE_RE.findall(value))
    if not digits:
        return None
    if len(digits) == 11 and digits[0] in {"7", "8"}:
        digits = "7" + digits[1:]
    elif len(digits) == 10:
        digits = "7" + digits
    return digits
