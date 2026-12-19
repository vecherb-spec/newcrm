from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

ONES = (
    "",
    "один",
    "два",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)
ONES_F = (
    "",
    "одна",
    "две",
    "три",
    "четыре",
    "пять",
    "шесть",
    "семь",
    "восемь",
    "девять",
)
TEENS = (
    "десять",
    "одиннадцать",
    "двенадцать",
    "тринадцать",
    "четырнадцать",
    "пятнадцать",
    "шестнадцать",
    "семнадцать",
    "восемнадцать",
    "девятнадцать",
)
TENS = ("", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто")
HUNDREDS = (
    "",
    "сто",
    "двести",
    "триста",
    "четыреста",
    "пятьсот",
    "шестьсот",
    "семьсот",
    "восемьсот",
    "девятьсот",
)
SCALES = (
    ("", "", "", False),
    ("тысяча", "тысячи", "тысяч", True),
    ("миллион", "миллиона", "миллионов", False),
    ("миллиард", "миллиарда", "миллиардов", False),
)


def _plural(n: int, forms: tuple[str, str, str]) -> str:
    n = abs(n) % 100
    if 11 <= n <= 14:
        return forms[2]
    last = n % 10
    if last == 1:
        return forms[0]
    if 2 <= last <= 4:
        return forms[1]
    return forms[2]


def _triad(value: int, feminine: bool) -> str:
    hundreds, rest = divmod(value, 100)
    parts: list[str] = []
    if hundreds:
        parts.append(HUNDREDS[hundreds])
    if 10 <= rest <= 19:
        parts.append(TEENS[rest - 10])
    else:
        tens, ones = divmod(rest, 10)
        if tens:
            parts.append(TENS[tens])
        if ones:
            parts.append((ONES_F if feminine else ONES)[ones])
    return " ".join(parts)


def rub_in_words(amount: Decimal | float | int | str) -> str:
    quantized = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "минус " if quantized < 0 else ""
    quantized = abs(quantized)
    rubles = int(quantized)
    kopecks = int((quantized - rubles) * 100)
    if rubles == 0:
        words = "ноль"
    else:
        chunks: list[str] = []
        scale = 0
        rest = rubles
        while rest:
            rest, triad = divmod(rest, 1000)
            if triad:
                one, few, many, feminine = SCALES[scale]
                piece = _triad(triad, feminine)
                if one:
                    piece = f"{piece} {_plural(triad, (one, few, many))}".strip()
                chunks.append(piece)
            scale += 1
        words = " ".join(reversed(chunks))
    rub_word = _plural(rubles, ("рубль", "рубля", "рублей"))
    kop_word = _plural(kopecks, ("копейка", "копейки", "копеек"))
    text = f"{sign}{words} {rub_word} {kopecks:02d} {kop_word}"
    return text[0].upper() + text[1:]


def vat_split(base: Decimal | float | int | str, *, with_vat: bool) -> dict[str, Decimal]:
    net = Decimal(str(base)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if not with_vat:
        return {"without_vat": net, "vat": Decimal("0.00"), "with_vat": net}
    vat = (net * Decimal("0.22")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"without_vat": net, "vat": vat, "with_vat": (net + vat).quantize(Decimal("0.01"))}
