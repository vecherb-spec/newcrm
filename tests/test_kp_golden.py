"""Golden checks against the production rules, catalog and КП template."""

import json
from pathlib import Path

from app.kp.engine import calculate_hardware
from app.kp.hw_calc import calc, load_rules
from app.kp.render import render_kp_html

ROOT = Path(__file__).resolve().parents[1] / "app" / "kp"
DATA = ROOT / "data"


def test_rules_and_catalog_are_the_official_files() -> None:
    rules = load_rules()
    assert rules["screen_markup"] == 1.45
    assert rules["screen_round"] == 1000
    assert rules["rate_markup_pct"] == 0
    assert rules["zip_pct"] == 3
    assert Path(rules["catalog"]).name == "catalog.json"
    catalog = json.loads(Path(rules["catalog"]).read_text(encoding="utf-8"))
    assert catalog["modules"]
    assert catalog["other"]


def test_indoor_3840x2080_p25_matches_hw_calc() -> None:
    # Frozen from hw_calc.calc at CBR 83.7995 (ref/usd_rate.json, 2026-12-09).
    result = calc(3840, 2080, 2.5, "indoor", rate=83.7995)
    assert result["grid"] == [12, 13]
    assert result["modules"] == 156
    assert result["modules_with_zip"] == 162
    assert result["card_layout"]["cards"] == 18
    assert result["psu_count"] == 18
    assert result["processor"] == "Видеопроцессор Novastar VC2"
    assert result["cost_rub"] == 310887
    assert result["cost_rub_no_vat"] == 254825
    assert result["screen_price"] == 369000
    assert result["suggested"]["install"] == 90000
    assert result["suggested"]["chef_install"] == 25000
    assert result["suggested"]["frame"] == 25000
    assert result["suggested"]["delivery"] == 20000
    magnets = next(row for row in result["bom"] if row["name"].startswith("Магнит"))
    assert magnets["qty"] == 630


def test_work_mode_is_chosen_by_the_request() -> None:
    install = calculate_hardware(3840, 2080, 2.5, env="indoor", rate=83.7995, use_chef=False)
    chef = calculate_hardware(3840, 2080, 2.5, env="indoor", rate=83.7995, use_chef=True)
    assert install["installation"] == 90000
    assert install["installation_name"] == "Монтаж"
    assert chef["installation"] == 25000
    assert chef["installation_name"] == "Шеф-монтаж"


def test_reference_kp_html_matches_template_totals() -> None:
    for name, total, with_vat, marker in (
        ("monolit_066.json", 2_083_000, 2_541_260, "ML1.53P"),
        ("example_4x2.json", 11_925_000, 14_548_500, "ML2.6 RENTAL PRO"),
    ):
        document = json.loads((DATA / name).read_text(encoding="utf-8"))
        html = render_kp_html(document)
        assert marker in html
        assert "КОММЕРЧЕСКОЕ" in html
        assert "Оборудование" in html
        assert f"{total:,}".replace(",", " ") in html or str(total) in html
        assert f"{with_vat:,}".replace(",", " ") in html or str(with_vat) in html
