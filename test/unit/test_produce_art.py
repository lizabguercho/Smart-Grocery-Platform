"""Tests for web/js/produce.js: which drawing a loose fruit or vegetable gets."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[2] / "web" / "js" / "produce.js"
MAC_SHELL = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
ENGINE = shutil.which("node") or (MAC_SHELL if Path(MAC_SHELL).exists() else None)

pytestmark = pytest.mark.skipif(ENGINE is None, reason="no JavaScript engine")

DRAWN = {
    "עגבניה": "tomato", "עגבניות שרי תפזורת": "cherryTomato", "חצילים ישראל": "eggplant", "אפרסק 75": "peach",
    'תפו"א לבן ארוז': "potato", "תפוח אדמה אדום": "potato", "תפוח עץ גאלה": "apple", 'תפו"ע סמיט': "apple",
    "פלפל אדום": "pepper", "פלפל חריף ירוק": "hotPepper", "כרוב לבן שלם חסלט": "cabbage", "דלורית": "butternut",
    "לימון": "lemon", "לימון ליים": "lime", "מארז אבוקדו ברשת": "avocado",
}
NOT_DRAWN = [
    "מנגו מיובש", "בננה צ'יפס", "פלפל שחור גרוס", "מלפפון חמוץ במשקל", "שום גבישי", "תירס לפופקורן", "כרוב סיני",
    "תפו\"א בגריל", "שזיף מגולען", "עגבניות מרוסקות", "חזה עוף", "מיץ תפוזים", "רסק עגבניות", "",
]


def drawings(products: list[dict], tmp_path: Path) -> list[dict | None]:
    script = tmp_path / "check.mjs"
    calls = f"{json.dumps(products)}.map(produceArt)"
    script.write_text(f"{MODULE.read_text('utf-8')}\n(globalThis.print ?? console.log)(JSON.stringify({calls}));\n", "utf-8")
    command = [ENGINE, "-m", str(script)] if ENGINE == MAC_SHELL else [ENGINE, str(script)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=20, check=True)
    return json.loads(done.stdout)


def test_loose_produce_gets_its_drawing(tmp_path) -> None:
    found = drawings([{"item_name": name, "per_kilogram": True} for name in DRAWN], tmp_path)
    assert {name: art and art["name"] for name, art in zip(DRAWN, found, strict=True)} == DRAWN
    assert all("undefined" not in art["svg"] for art in found)


def test_other_and_processed_products_get_none(tmp_path) -> None:
    found = drawings([{"item_name": name, "per_kilogram": True} for name in NOT_DRAWN], tmp_path)
    assert [name for name, art in zip(NOT_DRAWN, found, strict=True) if art] == []


def test_a_packaged_product_with_a_size_gets_none(tmp_path) -> None:
    packaged = [{"item_name": "תירס מתוק", "per_kilogram": False, "size": "340 g"}, {"item_name": None}]
    assert drawings(packaged, tmp_path) == [None, None]


def test_a_bare_name_without_a_size_counts_as_loose(tmp_path) -> None:
    found = drawings([{"item_name": name, "size": None} for name in ("פלפל אדום", "כרובית", "פלפל שחור", "תירס מתוק")], tmp_path)
    assert [art and art["name"] for art in found] == ["pepper", "cauliflower", None, None]


def test_the_colour_follows_the_variety(tmp_path) -> None:
    names = ["פלפל אדום", "פלפל צהוב", "ענבים שחורים", "ענבים ירוקים", "שזיף צהוב", "שזיף אדום"]
    found = drawings([{"item_name": name, "per_kilogram": True} for name in names], tmp_path)
    assert len({art["svg"] for art in found}) == len(names)
