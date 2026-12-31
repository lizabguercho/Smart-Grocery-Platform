"""Fresh fruit and vegetables: which searches ask for them, and how to find them.

Loose produce has one barcode per grower, each sold in few chains, so ranking by
chains puts jars, spices and frozen packs first: "פלפל" (pepper) listed no fresh
pepper at all. The web search lists the fresh ones first instead, counting all
growers of the same product together.

Chains also reuse the short in-store barcodes: 7290000000091 is a red pepper in one
chain and a drone in another. A price counts only in the chains whose own name for the
barcode is the same fruit or vegetable, and does not name another colour.

web/js/produce.js draws the same products and holds the same words
(test_fresh_produce.py compares the two).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from src.agent_platform.grocery.same_product import same_product_key

# A price counts only if the store published it within this many days of the newest load.
FRESH_PRICE_DAYS = 3

# The spellings of one product, without quote marks and dots ('תפו"א' is "תפוא").
PRODUCE: tuple[tuple[str, ...], ...] = (
    ("עגבניה", "עגבניות", "עגבנייה", "עגבנית"),
    ("מלפפון", "מלפפונים"),
    ("פלפל", "גמבה"),
    ("בצל", "בצלים"),
    ("תפוחי אדמה", "תפוח אדמה", "תפוא"),
    ("בטטה", "בטטות"),
    ("גזר",),
    ("כרוב",),
    ("כרובית",),
    ("ברוקולי",),
    ("קישוא", "קישואים", "זוקיני"),
    ("חציל", "חצילים"),
    ("דלעת",),
    ("דלורית",),
    ("שום",),
    ("סלק",),
    ("תירס",),
    ("פטריות", "פטריה", "פטריית", "שמפיניון"),
    ("תפוח עץ", "תפוע", "תפוחים", "תפוח"),
    ("אגס", "אגסים"),
    ("בננה", "בננות"),
    ("ענבים", "ענב"),
    ("תפוז", "תפוזים"),
    ("קלמנטינה", "קלמנטינות", "מנדרינה"),
    ("אשכולית", "אשכוליות"),
    ("פומלה", "פומלית"),
    ("לימון", "לימונים"),
    ("ליים",),
    ("אפרסק", "אפרסקים"),
    ("נקטרינה", "נקטרינות"),
    ("משמש", "משמשים"),
    ("שזיף", "שזיפים"),
    ("דובדבן", "דובדבנים"),
    ("מנגו",),
    ("אבוקדו",),
    ("רימון", "רימונים"),
    ("אפרסמון", "אפרסמונים"),
    ("תות", "תותים"),
    ("קיווי",),
    ("אננס",),
    ("אבטיח", "אבטיחים"),
    ("מלון", "מלונים"),
    ("תמר", "תמרים"),
)
# Dried, fried, pickled, ground... is another product.
PROCESSED = (
    "(^| )[בה]?(רסק|סלט|ציר|פירה|צילי|אבקה|אבקת|קוביות|פלחים|ירקות) |ציפס|מטוגן|מטוגנ|סוכר|מיובש|חמוצ|חמוץ|במלח"
    "|כבוש|קלוי|פופקורן|מיונז|בגריל|צלוי|גבישי|פרוס|מבושל|מתובל|ממולא|קפוא|מרוסק|חתוכ|בטעמ|בטעם|שחוק|טחון|גרוס|אנגלי|טבעי|טיבעי|פיצוחים"
    "|מגולען|גלעין|ללא גרעין|מעדן|בונבון|שוקולד|מצופה|פריך|רוטב|ממרח|ריבת|שימור"
)
# Another plant or product under the same first word: black pepper, a leek, a potato.
NOT_FRESH = {
    "פלפל": "שחור|לבן|יבש|שלם",
    "בצל": "ירוק",
    "שום": "ירוק",
    "כרוב": "סיני",
    "סלק": "עלים",
    "תפוח עץ": "עץ יבש|אדמה",
}
COLOURS = "אדום|אדומה|אדומים|אדומות|ירוק|ירוקה|ירוקים|צהוב|צהובה|צהובים|כתום|כתומה|סגול|לבן|לבנה|שחור|שחורים"
_PACKING = "(?:(?:מארז|בייבי|מיני) )?"
_QUOTES_AND_DOTS = re.compile("[\"'`׳״.]")


def fresh_produce_search(terms: Sequence[str]) -> tuple[str, str, str, list[str]] | None:
    """Parameters of SEARCH_FRESH_PRODUCE_SQL for a query's Hebrew variants; None when it is not about produce.

    "פלפל אדום" gives the regexes for names starting with "פלפל", for such a name with
    at most a colour after it, for what is not fresh, and the other words (["%אדום%"]).
    """

    for term in terms:
        words = " ".join(_QUOTES_AND_DOTS.sub("", term).split())
        for spellings in PRODUCE:
            name = next((s for s in sorted(spellings, key=len, reverse=True) if f"{words} ".startswith(f"{s} ")), None)
            if name is None:
                continue
            rest = words[len(name):].split()
            if re.search(PROCESSED, f"{words} ") or re.search(NOT_FRESH.get(spellings[0], "$^"), words):
                break
            start = f"^{_PACKING}({'|'.join(spellings)})"
            other = "|".join(filter(None, (PROCESSED, NOT_FRESH.get(spellings[0]))))
            return f"{start}($|[^א-ת])", f"{start}( ({COLOURS}))?$", other, [f"%{word}%" for word in rest]
    return None


def price_where_named_so(row: tuple[Any, ...]) -> tuple[Any, ...] | None:
    """A row of the fresh produce queries as [chain, price] pairs, without the chains that sell
    something else under this barcode; None when it is not fresh produce or no chain is left."""

    search = fresh_produce_search([row[1] or ""])
    if search is None:
        return None
    start, _, other, _ = search
    colours = _colours(row[1])
    prices = []
    for chain_id, price, chain_name in row[5] or []:
        name = " ".join(_QUOTES_AND_DOTS.sub("", chain_name).split())
        its_colours = _colours(chain_name)
        same_colour = not colours or not its_colours or bool(colours & its_colours)
        if re.search(start, name) and not re.search(other, f"{name} ") and same_colour:
            prices.append((chain_id, price))
    return (*row[:4], min(price for _, price in prices), prices) if prices else None


def _colours(name: str) -> set[str]:
    return {word[:3] for word in re.findall(rf"(?<![א-ת])(?:{COLOURS})(?![א-ת])", name)}


def fresh_first(rows: Sequence[tuple[Any, ...]], limit: int) -> list[tuple[Any, ...]]:
    """At most `limit` rows, one product's growers together, the products sold in most chains first."""

    products: dict[str, list[tuple[Any, ...]]] = {}
    for row in rows:
        products.setdefault(same_product_key(row[1]) or str(row[0]), []).append(row)
    ranked = sorted(products.values(), key=lambda growers: -len({chain for row in growers for chain, _ in row[5]}))
    return [row for growers in ranked for row in growers][:limit]
