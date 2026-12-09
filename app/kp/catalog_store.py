"""Read and replace the component catalog used by hw_calc."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / "ref" / "catalog.json"


def load() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def summary() -> dict:
    data = load()
    other = data.get("other") or {}
    return {
        "modules": len(data.get("modules") or []),
        "groups": {name: len(items) for name, items in other.items()},
        "source": data.get("source"),
        "usd_rate": data.get("usd_rate"),
        "usd_rate_date": data.get("usd_rate_date"),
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
    CATALOG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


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


def import_json(payload: bytes) -> dict:
    data = json.loads(payload.decode("utf-8"))
    save(data)
    return summary()


def import_supplier_xlsx(payload: bytes, rate: float, rate_date: str) -> dict:
    import openpyxl

    book = openpyxl.load_workbook(BytesIO(payload), data_only=True)
    sheet = book.active
    rows = []
    seen: set[str] = set()
    for row in sheet.iter_rows(min_row=4, values_only=True):
        # build_catalog.py: n, name, qty, unit, price = row[1:6]
        if len(row) < 6 or not isinstance(row[2], str) or not isinstance(row[5], (int, float)):
            continue
        name = row[2].strip()
        if not name or name in seen:
            continue
        seen.add(name)
        rows.append((name, float(row[5])))
    if len(rows) < 10:
        raise ValueError("Не похоже на прайс поставщика: мало строк с ценой")
    current = load()
    by_name = {}
    for item in current.get("modules") or []:
        by_name[item["name"]] = item
    for group in (current.get("other") or {}).values():
        for item in group:
            by_name[item["name"]] = item
    updated = 0
    for name, price in rows:
        if name in by_name:
            by_name[name]["usd"] = price
            updated += 1
    current["usd_rate"] = rate
    current["usd_rate_date"] = rate_date
    current["source"] = f"импорт xlsx, обновлено позиций: {updated}"
    save(current)
    result = summary()
    result["updated"] = updated
    return result
