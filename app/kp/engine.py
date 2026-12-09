"""Hardware BOM, lump sums and КП totals.

Numeric helpers match tools/hw_calc.py: float quantities, Python round, screen price
rounded to 1 000 ₽ from the net purchase × 1.45.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / "data" / "catalog.json"

SCREEN_MARKUP = 1.45
SCREEN_ROUND = 1000
VAT_RATE = 22
ZIP_PCT = 3
MODULE_ORDER_MULTIPLE = 2
MAGNETS_PER_MODULE = 4
PORT_PX = 650_000

# Archive medians plus the permanent overrides from kp/README.md (Максим, October 2026).
INSTALL_INDOOR = [(4, 60_000), (6, 50_000), (9, 90_000), (12, 80_000), (20, 125_000), (40, 150_000), (10**9, 200_000)]
INSTALL_OUTDOOR = [(6, 80_000), (9, 125_000), (16, 200_000), (25, 200_000), (40, 300_000), (10**9, 350_000)]
DELIVERY_INDOOR = [(5, 10_000), (12, 20_000), (20, 25_000), (40, 50_000), (10**9, 50_000)]
DELIVERY_OUTDOOR = [(5, 15_000), (12, 30_000), (25, 50_000), (10**9, 50_000)]

PROCESSORS: dict[str, tuple[int, int]] = {
    "Контроллер Novastar TB10 PLUS": (650_000, 1),
    "Контроллер Novastar TB20 PLUS": (650_000, 1),
    "Контроллер Novastar TB30": (650_000, 1),
    "Контроллер Novastar TB40": (1_300_000, 2),
    "Контроллер Novastar TB50": (1_300_000, 2),
    "Контроллер Novastar TB60": (2_300_000, 4),
    "Видеопроцессор Novastar VC2": (1_300_000, 2),
    "Видеопроцессор Novastar VC4": (2_600_000, 4),
    "Видеопроцессор Novastar VC6 Pro": (3_900_000, 6),
    "Видеопроцессор Novastar VC10 Pro": (6_500_000, 10),
    "Видеопроцессор Novastar VC16 Pro": (10_400_000, 16),
    "Видеопроцессор Novastar VC24": (15_600_000, 24),
    "Видеопроцессор Novastar VX400 Pro": (2_600_000, 4),
    "Видеопроцессор Novastar VX600 Pro": (3_900_000, 6),
    "Видеопроцессор Novastar VX1000 Pro": (6_500_000, 10),
    "Видеопроцессор Novastar VX2000 Pro": (13_000_000, 20),
}
TB_SERIES = [name for name in PROCESSORS if "TB" in name]
RENTAL_SERIES = [name for name in PROCESSORS if "VX" in name]

RECEIVING_CARD = "Приёмная карта Novastar MRV412-N (DH7512-N)"
CARD_LIMIT = {
    "max_w_px": 512,
    "max_h_px": 512,
    "max_px": 512 * 512,
    "max_px_common": 512 * 384,
    "modules_per_card": 10,
    "max_modules_per_card": 15,
}
PSU_INDOOR = "Блок питания 40A 5V 200W тонкий"
PSU_OUTDOOR = "Блок питания 60A 5V 300W тонкий"
MAGNET_NAME = "Магнитные держатели 13мм/4мм"
PATCH_1M = "Патчкорд UTP RJ-45 длина 1 м."
PATCH_10M = "Патчкорд UTP RJ-45 длина 10 м."
POWER_CABLE = "Кабель питания (35*25)"
GALVANIZED = "Оцинкованый профиль для крепления магнитов"
CORNER_2590 = "Уголок для профиля алюминиевого 2590F"
PROFILE_2590 = "Профиль алюминиевый 2590 (25×90)"
PROFILE_2590_RUB = 1966.88

SERVICE_KEYWORDS = (
    "монтаж",
    "доставк",
    "пусконалад",
    "работ",
    "услуг",
    "электрик",
    "коммутац",
    "настройк",
    "обучен",
    "демонтаж",
    "проектир",
    "подвес",
    "подряд",
)
EQUIPMENT_KEYWORDS = ("каркас", "конструкц", "экран", "процессор", "контроллер", "модул", "кейс", "ферма", "балк")

PITCH_CODES = {
    "307": 3.076,
    "391": 3.91,
    "186": 1.86,
    "153": 1.53,
    "125": 1.25,
    "25": 2.5,
    "250": 2.5,
    "40": 4.0,
    "4": 4.0,
    "5": 5.0,
    "50": 5.0,
}


def parse_pitch(value: str | float | int) -> float:
    """«307» is P3.076. A decimal is millimetres. Other integer codes are hundredths."""
    text = str(value).strip().lower().replace("p", "").replace(",", ".").replace(" ", "")
    if text in PITCH_CODES:
        return PITCH_CODES[text]
    if "." in text:
        return float(text)
    code = int(text)
    if str(code) in PITCH_CODES:
        return PITCH_CODES[str(code)]
    if code >= 100:
        return code / 100
    return float(code)


def pitch_for_distance(env: str, distance_m: float) -> float:
    """Outdoor/facade and indoor viewing-distance tables from kp/README.md."""
    if env == "outdoor":
        if distance_m <= 5:
            return 2.5
        if distance_m <= 6:
            return 3.076
        if distance_m < 10:
            return 4.0
        return 5.0
    if distance_m < 2:
        return 1.53
    if distance_m < 3:
        return 2.0
    if distance_m < 3.5:
        return 2.5
    if distance_m < 6:
        return 3.076
    return 4.0


def split_axis(n: int, block: int, allow_absorb: bool) -> list[int]:
    k, remainder = divmod(n, block)
    if remainder == 0:
        return [block] * k
    if k == 0:
        return [n]
    if allow_absorb:
        base, extra = divmod(n, k)
        return [base + 1] * extra + [base] * (k - extra)
    return [block] * k + [remainder]


def psu_group_layout(nx: int, ny: int, max_modules: int, preferred: tuple[int, int]) -> dict:
    """Same search as hw_calc.psu_group_layout. 15×24 with base 2×5 becomes 5×2 and 36 groups."""
    shapes = [preferred]
    if (preferred[1], preferred[0]) not in shapes:
        shapes.append((preferred[1], preferred[0]))
    best = None
    for index, (bw, bh) in enumerate(shapes):
        if bw * bh > max_modules:
            continue
        cols, rows = split_axis(nx, bw, False), split_axis(ny, bh, False)
        groups = [c * r for c in cols for r in rows]
        if not groups or max(groups) > max_modules:
            continue
        key = (len(groups), -max(groups), index, bw, bh)
        if best is None or key < best[0]:
            best = (key, {"cols": cols, "rows": rows, "groups": groups, "gw": bw, "gh": bh, "n": len(groups)})
    if best is None:
        raise ValueError(f"no PSU layout for {nx}×{ny}")
    return best[1]


def pack_whips(pieces_mm: list[int], whip_mm: int) -> int:
    bins: list[int] = []
    for piece in sorted(pieces_mm, reverse=True):
        for index, used in enumerate(bins):
            if used + piece <= whip_mm:
                bins[index] = used + piece
                break
        else:
            bins.append(piece)
    return len(bins)


def lookup(table: list[tuple[float, int]], area: float) -> int:
    for limit, value in table:
        if area < limit:
            return value
    return table[-1][1]


def ceil_to(n: int, multiple: int) -> int:
    if not multiple or multiple <= 1:
        return n
    remainder = n % multiple
    return n if remainder == 0 else n + (multiple - remainder)


def screen_price(cost_rub_no_vat: float, markup: float = SCREEN_MARKUP, step: int = SCREEN_ROUND) -> int:
    return int(round(cost_rub_no_vat * markup / step) * step)


def line_money(qty: int, usd: float, rate: float) -> dict:
    usd_sum = qty * usd
    return {
        "qty": qty,
        "usd": usd,
        "usd_sum": round(usd_sum, 2),
        "rub_unit": round(usd * rate, 2),
        "rub_sum": round(usd_sum * rate),
        "rub_unit_no_vat": round(usd / 1.22 * rate, 2),
        "rub_sum_no_vat": round(usd_sum / 1.22 * rate),
    }


def totals_with_vat(total_without_vat: int, vat_rate: int = VAT_RATE) -> dict:
    with_vat = round(total_without_vat * (1 + vat_rate / 100))
    return {
        "without_vat": total_without_vat,
        "vat_rate": vat_rate,
        "vat_amount": with_vat - total_without_vat,
        "with_vat": with_vat,
    }


def cost_section(name: str, forced: str | None = None) -> str:
    if forced in {"equipment", "services"}:
        return forced
    lowered = name.lower()
    if any(word in lowered for word in EQUIPMENT_KEYWORDS):
        return "equipment"
    if any(word in lowered for word in SERVICE_KEYWORDS):
        return "services"
    return "equipment"


def cost_groups(items: list[dict]) -> list[dict]:
    grouped = {"equipment": [], "services": []}
    titles = {"equipment": "Оборудование", "services": "Работы и услуги"}
    for item in items:
        grouped[cost_section(item.get("name", ""), item.get("section"))].append(item)
    return [{"title": titles[key], "items": grouped[key]} for key in ("equipment", "services") if grouped[key]]


def kp_type(placement: str, env: str, mount_label: str = "") -> str:
    text = f"{placement} {mount_label}".lower()
    for key, label in (
        ("окно", "в окно"),
        ("window", "в окно"),
        ("отдельностоящ", "отдельностоящий"),
        ("freestanding", "отдельностоящий"),
        ("фасад", "фасад"),
        ("facade", "фасад"),
        ("пилон", "пилон"),
        ("прокат", "прокатный"),
        ("rental", "прокатный"),
    ):
        if key in text:
            return label
    if env == "outdoor":
        return "уличный"
    return "интерьерный"


def kp_file_name(width_mm: int, height_mm: int, pitch: float, kind: str) -> str:
    pitch_text = f"{pitch:g}".replace(".", ",")
    return f"Medialive КП {width_mm}×{height_mm} P{pitch_text} {kind}.pdf"


def payment_split(with_vat: int) -> tuple[int, int]:
    prepay = round(with_vat * 0.8)
    return prepay, with_vat - prepay


@lru_cache
def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def item_index(catalog: dict | None = None) -> dict[str, dict]:
    catalog = catalog or load_catalog()
    index: dict[str, dict] = {}
    for module in catalog["modules"]:
        index[module["name"]] = module
    for group in catalog["other"].values():
        for item in group:
            index[item["name"]] = item
    return index


def _module(index: dict[str, dict], pitch: float, env: str, hz: int) -> dict:
    env_ru = "Интерьер" if env == "indoor" else "Улица"
    found = [
        item
        for item in index.values()
        if item.get("env") == env_ru
        and abs(float(item.get("pitch", -1)) - pitch) < 1e-6
        and item.get("w") == 320
        and item.get("h") == 160
        and item.get("feat") == "—"
    ]
    if not found:
        found = [
            item
            for item in index.values()
            if item.get("env") == env_ru and abs(float(item.get("pitch", -1)) - pitch) < 1e-6
        ]
    if not found:
        raise ValueError(f"в прайсе нет модуля P{pitch:g} ({env_ru})")
    return min(found, key=lambda item: (abs(int(item.get("hz") or 0) - hz), float(item["usd"])))


def _pick_processor(index: dict[str, dict], pixels: int, series: list[str]) -> str:
    fitting = []
    for name in series:
        if name not in index or name not in PROCESSORS:
            continue
        capacity, ports = PROCESSORS[name]
        if capacity >= pixels and ports * PORT_PX >= pixels:
            fitting.append((float(index[name]["usd"]), name))
    if not fitting:
        raise ValueError(f"нет контроллера на {pixels} пикселей")
    return min(fitting)[1]


def suggested_lumps(
    *,
    env: str,
    area: float,
    pitch: float,
    placement: str,
    needs_installation: bool,
    small_facade: bool,
) -> dict:
    install_table = INSTALL_INDOOR if env == "indoor" else INSTALL_OUTDOOR
    delivery_table = DELIVERY_INDOOR if env == "indoor" else DELIVERY_OUTDOOR
    frame_raw = 7000 + 2000 * area if env == "indoor" else 2500 + 4500 * area
    frame = max(10_000, int(round(frame_raw / 5000) * 5000))
    install = lookup(install_table, area)
    chef = 25_000 if env == "indoor" else 50_000
    delivery = lookup(delivery_table, area)
    if env == "indoor" and 10 <= area <= 20:
        frame = 25_000
    elif env == "indoor" and area < 10:
        frame = min(frame, 25_000)
    if env == "indoor" and 12 <= area <= 20:
        delivery = 25_000
    if placement == "window" and area <= 5:
        chef = 20_000
    if small_facade:
        frame = 10_000
        chef = 30_000
    if placement == "suspended":
        frame = 0
    if pitch < 2:
        install = int(round(install * 1.5 / 5000) * 5000)
        chef = int(round(chef * 1.5 / 5000) * 5000)
    delivery_no_install = 10_000 if area <= 5 else delivery
    return {
        "install": install if needs_installation else 0,
        "chef_install": chef,
        "frame": frame,
        "delivery": delivery_no_install if not needs_installation else delivery,
        "delivery_no_install": delivery_no_install,
    }


def _bom_row(index: dict[str, dict], name: str, qty: int, rate: float, note: str, usd: float | None = None) -> dict:
    if usd is None:
        if name not in index:
            raise ValueError(f"нет в прайсе: {name}")
        usd = float(index[name]["usd"])
    row = {"name": name, "note": note, **line_money(qty, usd, rate)}
    return row


def calculate_hardware(
    width_mm: int,
    height_mm: int,
    pitch: float,
    *,
    env: str = "indoor",
    placement: str = "wall",
    hz: int = 3840,
    rate: float,
    screen_count: int = 1,
    needs_installation: bool = True,
    catalog: dict | None = None,
    install_override: int | None = None,
    frame_override: int | None = None,
    delivery_override: int | None = None,
    use_chef: bool = False,
) -> dict:
    if screen_count < 1:
        raise ValueError("количество экранов должно быть больше нуля")
    if placement in {"facade", "outdoor"} and pitch < 5:
        # Caller may already have substituted P5. Kept as a flag only.
        pass
    index = item_index(catalog)
    area_one = width_mm * height_mm / 1e6
    small_facade = placement == "facade" and env == "outdoor" and area_one <= 2
    module = _module(index, pitch, env, hz)
    flags: list[str] = []
    nx, ny = width_mm // module["w"], height_mm // module["h"]
    if nx < 1 or ny < 1:
        raise ValueError("экран меньше одного модуля")
    if nx * module["w"] != width_mm or ny * module["h"] != height_mm:
        flags.append(
            f"{width_mm}×{height_mm} не кратен модулю {module['w']}×{module['h']}; "
            f"в расчёте {nx * module['w']}×{ny * module['h']}"
        )
        width_mm, height_mm = nx * module["w"], ny * module["h"]
    modules = nx * ny
    if env == "indoor":
        layout = psu_group_layout(nx, ny, 10, (2, 5))
        psu_name = PSU_INDOOR
    else:
        layout = psu_group_layout(nx, ny, 6, (3, 2))
        psu_name = PSU_OUTDOOR
    cards = layout["n"]
    psus = layout["n"]
    max_px = CARD_LIMIT["max_px"] if hz >= 3840 else CARD_LIMIT["max_px_common"]
    group_px = layout["gw"] * layout["gh"] * module["rx"] * module["ry"]
    if group_px > max_px:
        flags.append("группа БП превышает лимит карты — нужна дополнительная карта")
    pixels = nx * module["rx"] * ny * module["ry"]
    series = TB_SERIES if env == "outdoor" or placement in {"window", "facade"} else list(PROCESSORS)
    processor = _pick_processor(index, pixels * screen_count if False else pixels, series)
    ports_used = max(1, math.ceil(pixels / PORT_PX))
    zip_modules_one = math.ceil(modules * ZIP_PCT / 100)
    modules_order = ceil_to(modules + zip_modules_one, MODULE_ORDER_MULTIPLE)
    zip_modules = modules_order - modules
    magnets = MAGNETS_PER_MODULE * modules
    rows = [
        _bom_row(index, module["name"], (modules + zip_modules) * screen_count, rate,
                 f"{modules * screen_count} + {zip_modules * screen_count} ЗИП ({ZIP_PCT}%)"),
        _bom_row(index, RECEIVING_CARD, cards * screen_count + 1, rate, f"{cards} на экран; + 1 ЗИП на объект"),
        _bom_row(index, psu_name, psus * screen_count + 1, rate, f"{psus} на экран; + 1 ЗИП на объект"),
        _bom_row(index, processor, screen_count, rate, f"{pixels} пикс на экран; портов {ports_used}"),
        _bom_row(index, MAGNET_NAME, magnets * screen_count, rate, f"{MAGNETS_PER_MODULE} на модуль, без ЗИП"),
        _bom_row(index, PATCH_1M, cards * screen_count, rate, "по числу рабочих приёмных карт"),
        _bom_row(index, PATCH_10M, ports_used * screen_count, rate, "контроллер → первая карта"),
        _bom_row(
            index,
            POWER_CABLE,
            ceil_to(psus * screen_count, 20),
            rate,
            f"{psus * screen_count} рабочих БП, заказ кратно 20",
        ),
    ]
    if small_facade:
        posts = max(0, math.ceil(width_mm / 1000) - 1)
        pieces = [width_mm, width_mm, height_mm, height_mm] + [height_mm] * posts
        whips = pack_whips(pieces, 2900)
        strips = 2 * nx
        galv = pack_whips([height_mm] * strips, 3000)
        corners = 4 + 2 * posts
        profile_usd = PROFILE_2590_RUB / rate
        rows += [
            _bom_row(index, PROFILE_2590, whips * screen_count, rate, f"{whips} хлыста по 2,9 м на экран", profile_usd),
            _bom_row(index, GALVANIZED, galv * screen_count, rate, f"{strips} полос оцинковки"),
            _bom_row(index, CORNER_2590, corners * screen_count, rate, "уголки каркаса"),
        ]
        flags.append("маленький фасад: монолит на профиле 25×90, оцинковка и уголки в закупке")
    usd_total = round(sum(row["usd_sum"] for row in rows), 2)
    cost_with_vat = round(usd_total * rate)
    cost_no_vat = round(sum(row["rub_sum_no_vat"] for row in rows))
    one_screen_net = cost_no_vat / screen_count
    price_one = screen_price(one_screen_net)
    lumps = suggested_lumps(
        env=env,
        area=area_one * screen_count,
        pitch=pitch,
        placement=placement,
        needs_installation=needs_installation,
        small_facade=small_facade,
    )
    frame = frame_override if frame_override is not None else lumps["frame"]
    delivery = delivery_override if delivery_override is not None else lumps["delivery"]
    if use_chef:
        work = install_override if install_override is not None else lumps["chef_install"]
        work_name = "Шеф-монтаж"
    else:
        work = install_override if install_override is not None else lumps["install"]
        work_name = "Монтаж под ключ" if work else ""
    return {
        "size": [width_mm, height_mm],
        "pitch": pitch,
        "env": env,
        "placement": placement,
        "hz": hz,
        "screen_count": screen_count,
        "grid": [nx, ny],
        "modules": modules * screen_count,
        "modules_with_zip": (modules + zip_modules) * screen_count,
        "resolution": [nx * module["rx"], ny * module["ry"]],
        "area_m2": round(area_one * screen_count, 3),
        "module": module["name"],
        "processor": processor,
        "psu": psu_name,
        "psu_count": psus * screen_count,
        "cards": cards * screen_count,
        "rate": rate,
        "bom": rows,
        "usd_total": usd_total,
        "cost_rub": cost_with_vat,
        "cost_rub_no_vat": cost_no_vat,
        "screen_price_one": price_one,
        "screen_price": price_one * screen_count,
        "suggested": lumps,
        "frame": frame,
        "delivery": delivery,
        "installation": work,
        "installation_name": work_name,
        "flags": flags,
        "small_facade": small_facade,
    }


def build_quote_items(calc: dict) -> list[dict]:
    pitch = f"{calc['pitch']:g}".replace(".", ",")
    width, height = calc["size"]
    env_word = "уличные" if calc["env"] == "outdoor" else "интерьерные"
    items = [
        {
            "name": f"Светодиодный экран {width} x {height} P{pitch}, {env_word} модули",
            "qty": calc["screen_count"],
            "unit": "шт",
            "price": calc["screen_price_one"],
            "section": "equipment",
        }
    ]
    items.append(
        {
            "name": calc["processor"],
            "qty": calc["screen_count"],
            "unit": "шт",
            "price": "включено",
            "section": "equipment",
        }
    )
    if calc["frame"]:
        items.append(
            {
                "name": "Каркас для монтажа",
                "qty": 1,
                "unit": "шт",
                "price": calc["frame"],
                "section": "equipment",
            }
        )
    if calc["installation"]:
        items.append(
            {
                "name": calc["installation_name"],
                "qty": 1,
                "unit": "шт",
                "price": calc["installation"],
                "section": "services",
            }
        )
    if calc["delivery"]:
        items.append({"name": "Доставка", "qty": 1, "unit": "шт", "price": calc["delivery"], "section": "services"})
    return items


def quote_totals(items: list[dict], vat_rate: int = VAT_RATE) -> dict:
    equipment = services = 0
    for item in items:
        price = item.get("price")
        if not isinstance(price, (int, float)):
            continue
        amount = int(price) * int(item.get("qty") or 1)
        if cost_section(item["name"], item.get("section")) == "services":
            services += amount
        else:
            equipment += amount
    total = equipment + services
    vat = totals_with_vat(total, vat_rate)
    prepay, rest = payment_split(vat["with_vat"])
    return {
        "equipment": equipment,
        "services": services,
        "without_vat": total,
        "vat_amount": vat["vat_amount"],
        "with_vat": vat["with_vat"],
        "vat_rate": vat_rate,
        "prepay_80": prepay,
        "rest_20": rest,
        "groups": cost_groups(items),
    }


def internal_economics(calc: dict, totals: dict, *, contractors: int = 0, other: int = 0) -> dict:
    purchase = int(calc["cost_rub_no_vat"])
    client = int(totals["without_vat"])
    delivery = int(calc["delivery"] or 0)
    installation = int(calc["installation"] or 0)
    hardware_sale = int(totals["equipment"])
    profit = client - purchase - delivery - installation - contractors - other
    # Hardware margin is sale of equipment minus its purchase; services are pass-through unless overridden.
    margin_base = client or 1
    purchase_base = purchase or 1
    return {
        "purchase_rub": purchase,
        "purchase_with_vat_rub": int(calc["cost_rub"]),
        "client_price_rub": client,
        "client_with_vat_rub": int(totals["with_vat"]),
        "profit_rub": profit,
        "margin_percent": round(profit / margin_base * 100, 2),
        "markup_percent": round((hardware_sale - purchase) / purchase_base * 100, 2),
        "vat_rub": int(totals["vat_amount"]),
        "delivery_rub": delivery,
        "installation_rub": installation,
        "contractors_rub": contractors,
        "other_expenses_rub": other,
        "equipment_sale_rub": hardware_sale,
        "services_sale_rub": int(totals["services"]),
    }


def default_terms(valid_until: str) -> list[dict[str, str]]:
    return [
        {
            "label": "УСЛОВИЯ ОПЛАТЫ:",
            "text": (
                "предоплата 80% от общей стоимости заказа на основании счёта; "
                "оставшиеся 20% — в течение 5 рабочих дней после УПД."
            ),
        },
        {"label": "СРОКИ ПОСТАВКИ ЭКРАНА ЗАКАЗЧИКУ:", "text": "20 рабочих дней"},
        {"label": "ГАРАНТИЯ:", "text": "3 года"},
        {"label": "СРОК ДЕЙСТВИЯ ПРЕДЛОЖЕНИЯ:", "text": f"до {valid_until}"},
        {
            "label": "",
            "text": (
                "Стоимость оборудования рассчитана по курсу ЦБ РФ на дату КП. "
                "При изменении курса более чем на 3% до момента оплаты возможен пересчёт."
            ),
        },
    ]
