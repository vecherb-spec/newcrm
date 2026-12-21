"""Active p10 price list. The calculator reads only this file.

USD prices come from the supplier xlsx. The ЦБ rate is applied on the
payment day, with no extra percent. A new import replaces the active list
and keeps the previous file in history.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED_PATH = ROOT / "ref" / "catalog.json"

MODULE_RE = re.compile(
    r"Dahua (интерьерный|уличный) P([\d.]+) (\d+)[xXх](\d+)\s*(?:(\d+) Hz)?\s*(.*)",
    re.IGNORECASE,
)
RES_FIX = {(1.53, 320): 208, (1.53, 160): 104}


def catalog_path() -> Path:
    override = os.environ.get("CATALOG_PATH") or os.environ.get("MEDIALIVE_CATALOG_PATH")
    if override:
        return Path(override)
    return SEED_PATH


def history_dir() -> Path:
    override = os.environ.get("PRICE_HISTORY_DIR")
    if override:
        return Path(override)
    return catalog_path().parent / "history"


def ensure_catalog() -> Path:
    path = catalog_path()
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SEED_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def load() -> dict:
    return json.loads(ensure_catalog().read_text(encoding="utf-8"))


def summary() -> dict:
    data = load()
    other = data.get("other") or {}
    return {
        "modules": len(data.get("modules") or []),
        "groups": {name: len(items) for name, items in other.items()},
        "source": data.get("source"),
        "usd_rate": data.get("usd_rate"),
        "usd_rate_date": data.get("usd_rate_date"),
        "rows": data.get("rows"),
        "history": list_history(),
    }


def search(query: str, limit: int = 30) -> list[dict]:
    needle = query.casefold()
    found = []
    data = load()
    rows = list(data.get("modules") or [])
    for group in (data.get("other") or {}).values():
        rows.extend(group)
    for item in rows:
        name = str(item.get("name") or "")
        if needle in name.casefold():
            found.append({"name": name, "usd": item.get("usd"), "group": item.get("env") or item.get("unit")})
        if len(found) >= limit:
            break
    return found


def save(data: dict) -> None:
    if "modules" not in data or "other" not in data:
        raise ValueError("В каталоге нужны разделы modules и other")
    path = ensure_catalog()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def list_history() -> list[dict]:
    index = history_dir() / "index.json"
    if not index.is_file():
        return []
    try:
        rows = json.loads(index.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return list(rows)


def _archive_current(filename: str, rows: int) -> dict:
    folder = history_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = folder / f"catalog-{stamp}.json"
    current = ensure_catalog()
    target.write_text(current.read_text(encoding="utf-8"), encoding="utf-8")
    entry = {
        "id": stamp,
        "file": target.name,
        "replaced_at": datetime.now(UTC).isoformat(),
        "rows": rows,
        "source_filename": filename,
    }
    index = list_history()
    index.insert(0, entry)
    (folder / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return entry


def update_price(name: str, usd: float) -> None:
    data = load()
    found = False
    for item in data.get("modules") or []:
        if item.get("name") == name:
            item["usd"] = usd
            found = True
    for group in (data.get("other") or {}).values():
        for item in group:
            if item.get("name") == name:
                item["usd"] = usd
                found = True
    if not found:
        raise ValueError(f"Позиция не найдена: {name}")
    save(data)


def import_json(payload: bytes, filename: str = "catalog.json") -> dict:
    data = json.loads(payload.decode("utf-8"))
    if "modules" not in data or "other" not in data:
        raise ValueError("В каталоге нужны разделы modules и other")
    archived = _archive_current(filename, len(data.get("modules") or []))
    save(data)
    result = summary()
    result["archived"] = archived
    result["message"] = "Прайс заменён. Предыдущий список сохранён в истории."
    return result


def _header_map(cells: tuple) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, cell in enumerate(cells):
        text = re.sub(r"\s+", " ", str(cell or "")).strip().casefold()
        if not text:
            continue
        if text in {"№", "n", "no", "номер"} or text.startswith("№"):
            found["n"] = index
        elif "товар" in text or "услуг" in text:
            found["name"] = index
        elif "кол" in text:
            found["qty"] = index
        elif text.startswith("ед"):
            found["unit"] = index
        elif "usd" in text or "$" in text or "цена" in text:
            found.setdefault("price", index)
    if "name" not in found or "price" not in found:
        raise ValueError(
            "В шапке прайса нужны колонки «Товары (работы, услуги)» и «Цена, $ (USD)»"
        )
    return found


def _price(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(" ", "").replace(",", ".")
    text = text.replace("$", "").replace("usd", "").replace("USD", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_p10_xlsx(payload: bytes) -> list[dict]:
    import openpyxl

    book = openpyxl.load_workbook(BytesIO(payload), data_only=True)
    sheet = book.active
    header_row = None
    columns: dict[str, int] | None = None
    for index, raw in enumerate(sheet.iter_rows(values_only=True), start=1):
        try:
            columns = _header_map(tuple(raw or ()))
        except ValueError:
            continue
        header_row = index
        break
    if header_row is None or columns is None:
        raise ValueError(
            "Не найдена шапка прайса: №, Товары (работы, услуги), Кол-во, Ед, Цена, $ (USD)"
        )
    rows = []
    seen: set[str] = set()
    for raw in sheet.iter_rows(min_row=header_row + 1, values_only=True):
        name = raw[columns["name"]] if columns["name"] < len(raw) else None
        price = _price(raw[columns["price"]] if columns["price"] < len(raw) else None)
        if not isinstance(name, str) or not name.strip() or price is None:
            continue
        name = name.strip()
        if name in seen:
            continue
        seen.add(name)
        unit = None
        if "unit" in columns and columns["unit"] < len(raw):
            unit = raw[columns["unit"]]
        qty = None
        if "qty" in columns and columns["qty"] < len(raw):
            qty = raw[columns["qty"]]
        rows.append({"name": name, "unit": str(unit).strip() if unit else "шт", "qty": qty, "usd": price})
    if not rows:
        raise ValueError("В прайсе нет строк с названием и ценой в USD")
    return rows


def _category(name: str) -> str:
    folded = name.casefold()
    if folded.startswith("светодиодный модуль"):
        return "Модули"
    if "кейс" in folded:
        return "Прочее"
    if "кабинет" in folded or folded.startswith("балка") or folded.startswith("плашка"):
        return "Кабинеты"
    if "блок питания" in folded or "вентилятор" in folded:
        return "Питание"
    if "приёмная карта" in folded or "приемная карта" in folded:
        return "Приёмные карты"
    if any(key in folded for key in ("передающая карта", "медиаконвертер", "sfp", "hub/")):
        return "Передающие карты"
    if any(key in folded for key in ("контроллер", "процессор", "novastar h ", "проигрыватель")):
        return "Контроллеры"
    if any(key in folded for key in ("патчкорд", "перемычка", "разъем", "кабель", "шлейф")):
        return "Кабели"
    return "Прочее"


def _previous_by_name(data: dict) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for item in data.get("modules") or []:
        found[item["name"]] = item
    for group in (data.get("other") or {}).values():
        for item in group:
            found[item["name"]] = item
    return found


def catalog_from_rows(rows: list[dict], previous: dict | None = None) -> dict:
    old = _previous_by_name(previous or {})
    modules = []
    other: dict[str, list] = {}
    for row in rows:
        name = row["name"]
        price = float(row["usd"])
        kind = _category(name)
        if kind == "Модули":
            match = MODULE_RE.search(name)
            if match is None:
                other.setdefault("Прочее", []).append({"name": name, "unit": row["unit"] or "шт", "usd": price})
                continue
            env, pitch_text, width_text, height_text, hz_text, rest = match.groups()
            pitch = float(pitch_text)
            width = int(width_text)
            height = int(height_text)
            prior = old.get(name) or {}
            rx = prior.get("rx", RES_FIX.get((pitch, width), round(width / pitch)))
            ry = prior.get("ry", RES_FIX.get((pitch, height), round(height / pitch)))
            per_m2 = 1e6 / (width * height)
            feature = (rest or "").strip().replace("Гибкий", "гибкий") or prior.get("feat") or "—"
            item = {
                "name": name,
                "env": "Интерьер" if env.lower().startswith("инт") else "Улица",
                "pitch": pitch,
                "w": width,
                "h": height,
                "hz": int(hz_text) if hz_text else prior.get("hz"),
                "feat": feature,
                "rx": rx,
                "ry": ry,
                "px_m2": round(rx * ry * per_m2),
                "mod_m2": round(per_m2, 2),
                "usd": price,
                "usd_m2": round(price * per_m2, 2),
            }
            if prior.get("fav"):
                item["fav"] = True
            modules.append(item)
            continue
        other.setdefault(kind, []).append({"name": name, "unit": row["unit"] or "шт", "usd": price})
    modules.sort(key=lambda item: (item["env"] != "Интерьер", item["w"] * item["h"] != 320 * 160, item["pitch"], item["hz"] or 0))
    return {
        "source": "Прайс p10, цены в USD за позицию. Курс ЦБ на день оплаты, без надбавки.",
        "usd_rate": None,
        "usd_rate_date": None,
        "rows": len(rows),
        "modules": modules,
        "other": other,
    }


def import_supplier_xlsx(payload: bytes, rate: float = 0, rate_date: str = "", filename: str = "price.xlsx") -> dict:
    del rate, rate_date
    rows = parse_p10_xlsx(payload)
    archived = _archive_current(filename, len(rows))
    save(catalog_from_rows(rows, load()))
    result = summary()
    result["updated"] = len(rows)
    result["rows"] = len(rows)
    result["archived"] = archived
    result["message"] = (
        f"Активный прайс заменён: {len(rows)} позиций в USD. "
        "Курс подставляется из ЦБ в день оплаты, без надбавки. Предыдущий прайс в истории."
    )
    return result
