"""The commercial-offer engine must follow the production scripts' arithmetic."""

from datetime import date

from app.kp.engine import (
    build_quote_items,
    calculate_hardware,
    cost_groups,
    kp_file_name,
    line_money,
    parse_pitch,
    payment_split,
    pitch_for_distance,
    psu_group_layout,
    quote_totals,
    screen_price,
    totals_with_vat,
)
from app.kp.message import build_cover_text, sanitize_client_text
from app.kp.render import quote_payload_from_calc, render_quote_html, render_quote_pdf


def test_pitch_code_307_is_p3076() -> None:
    assert parse_pitch("307") == 3.076
    assert parse_pitch("P2,5") == 2.5
    assert parse_pitch(2.5) == 2.5


def test_outdoor_distance_10m_is_p5() -> None:
    assert pitch_for_distance("outdoor", 10) == 5.0
    assert pitch_for_distance("outdoor", 5) == 2.5
    assert pitch_for_distance("indoor", 4) == 3.076
    assert pitch_for_distance("indoor", 2) == 2.0


def test_psu_groups_match_hw_calc_15_by_24() -> None:
    layout = psu_group_layout(15, 24, 10, (2, 5))
    assert layout["n"] == 36
    assert (layout["gw"], layout["gh"]) == (5, 2)


def test_line_money_matches_sample_arithmetic() -> None:
    # hw_calc: rub_sum = round(qty * usd * rate). Sample line 84 × 34.94 at 82.1664.
    assert line_money(84, 34.94, 82.1664)["rub_sum"] == 241155
    assert line_money(84, 34.94, 82.1664)["usd_sum"] == 2934.96


def test_screen_price_is_net_purchase_times_145_to_thousand() -> None:
    assert screen_price(100_000) == 145_000
    assert screen_price(100_400) == 146_000


def test_vat_matches_reference_kp_170000() -> None:
    # Build HTML of «800×1600 в окно»: 170 000 without VAT → 37 400 VAT → 207 400.
    totals = totals_with_vat(170_000)
    assert totals["vat_amount"] == 37_400
    assert totals["with_vat"] == 207_400
    prepay, rest = payment_split(207_400)
    assert prepay + rest == 207_400
    assert prepay == round(207_400 * 0.8)


def test_cost_table_splits_like_make_kp() -> None:
    items = [
        {"name": "Светодиодный экран 800 x 1600", "qty": 1, "price": 90_000, "section": "equipment"},
        {"name": "Каркас для монтажа", "qty": 1, "price": 10_000},
        {"name": "Монтаж под ключ", "qty": 1, "price": 60_000},
        {"name": "Доставка", "qty": 1, "price": 10_000},
    ]
    groups = cost_groups(items)
    assert [group["title"] for group in groups] == ["Оборудование", "Работы и услуги"]
    totals = quote_totals(items)
    assert totals["without_vat"] == 170_000
    assert totals["equipment"] == 100_000
    assert totals["services"] == 70_000


def test_file_name_has_no_date_city_or_number() -> None:
    name = kp_file_name(800, 1600, 4, "в окно")
    assert name == "Medialive КП 800×1600 P4 в окно.pdf"
    assert "2026" not in name
    assert "Москва" not in name


def test_hardware_quote_for_exact_module_grid() -> None:
    calc = calculate_hardware(3840, 1600, 2.5, env="indoor", placement="wall", rate=80.0, needs_installation=True)
    assert calc["grid"] == [12, 10]
    assert calc["modules"] == 120
    assert calc["screen_price"] == screen_price(calc["cost_rub_no_vat"])
    assert calc["screen_price"] % 1000 == 0
    totals = quote_totals(build_quote_items(calc))
    assert totals["without_vat"] > calc["screen_price"]
    assert all("Москва" not in item["name"] for group in totals["groups"] for item in group["items"])
    assert any(item["name"] == "Доставка" for item in totals["groups"][1]["items"])


def test_small_screen_without_install_delivery_is_10000() -> None:
    calc = calculate_hardware(
        960,
        640,
        4,
        env="indoor",
        placement="window",
        rate=80,
        needs_installation=False,
    )
    assert calc["area_m2"] <= 5
    assert calc["delivery"] == 10_000
    assert calc["installation"] == 0


def test_cover_text_rules() -> None:
    text = build_cover_text(
        client_name="Анна",
        manager_name="Максим",
        width_mm=800,
        height_mm=1600,
        pitch=4,
        placement="window",
        env="outdoor",
        includes_frame=True,
        includes_installation=True,
        installation_name="Монтаж под ключ",
        includes_delivery=True,
        recent_chat=False,
    )
    assert "Medialive" in text
    assert "удобн" not in text.lower()
    assert "₽" not in text
    assert "просмотр" not in text.lower()
    assert "Москва" not in text
    again = build_cover_text(
        client_name="Анна",
        manager_name="Максим",
        width_mm=800,
        height_mm=1600,
        pitch=4,
        placement="window",
        env="outdoor",
        includes_frame=False,
        includes_installation=False,
        installation_name="",
        includes_delivery=True,
        recent_chat=True,
    )
    assert not again.lower().startswith("анна")
    assert "добрый день" not in again.lower()
    dirty = sanitize_client_text("Цена 100 000 ₽, когда вам удобно, MediaLive, Москва", cities=["Москва"])
    assert "₽" not in dirty
    assert "удобн" not in dirty.lower()
    assert "MediaLive" not in dirty
    assert "Medialive" in dirty
    assert "Москва" not in dirty


def test_pdf_contains_commercial_sections_and_not_internal_profit() -> None:
    calc = calculate_hardware(1600, 960, 2.5, env="indoor", rate=82.0, needs_installation=True)
    totals = quote_totals(build_quote_items(calc))
    payload = quote_payload_from_calc(calc, totals, number="2026-12-001", issued_on=date(2026, 12, 8), model="ML2.5")
    html = render_quote_html(payload)
    assert "Оборудование" in html
    assert "Работы и услуги" in html
    assert "80%" in html
    assert "5 рабочих дней" in html
    assert "более чем на 3%" in html
    assert "Профит" not in html
    assert "закупк" not in html.lower()
    assert payload["valid_until"] == "22.12.2026"
    pdf = render_quote_pdf(payload)
    assert pdf.startswith(b"%PDF")
