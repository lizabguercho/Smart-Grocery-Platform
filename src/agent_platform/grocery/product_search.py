"""Product search, shared by the chat tools and the web app.

Catalogue names are Hebrew. A query in English is searched by its Hebrew words,
then in the products' English names (`item_name_en`), which are still being
filled in: the more products have one, the fewer words this file has to know.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, Protocol

from src.agent_platform.grocery import queries
from src.agent_platform.grocery.fresh_produce import (
    FRESH_PRICE_DAYS,
    fresh_first,
    fresh_produce_search,
    price_where_named_so,
)

# Fresh produce fills at most this share of the web app's list; packaged products get the rest.
FRESH_SHARE = 2 / 3
MAX_FRESH_ROWS = 200

SEARCH_PATTERN_TEMPLATE = "%{term}%"
# Pack/unit words vary in the catalogue (יח / יחי / יחידות / units), so exact
# phrase search often misses real products. These tokens are dropped when
# building a broader fallback.
SEARCH_FILLER_TOKENS = frozenset(
    {
        "יחידות",
        "יחידה",
        "יחי",
        "יח",
        "units",
        "unit",
        "pack",
        "pcs",
        "pc",
        "liter",
        "litre",
        "liters",
        "litres",
        "kilogram",
        "kilograms",
        "kg",
    }
)
# Catalogue names are Hebrew, so English grocery words are searched in Hebrew.
# Phrases come first: "olive oil" is not "olives" and "oil".
ENGLISH_PHRASE_ALIASES: tuple[tuple[str, str], ...] = (
    ("coca cola", "קוקה קולה"),
    ("coca-cola", "קוקה קולה"),
    ("coke zero", "קוקה קולה זירו"),
    ("orange juice", "מיץ תפוזים"),
    ("apple juice", "מיץ תפוחים"),
    ("grape juice", "מיץ ענבים"),
    ("mineral water", "מים מינרלים"),
    ("sparkling water", "מים מוגזים"),
    ("soda water", "סודה"),
    ("instant coffee", "קפה נמס"),
    ("green tea", "תה ירוק"),
    ("soy milk", "משקה סויה"),
    ("almond milk", "משקה שקדים"),
    ("oat milk", "משקה שיבולת שועל"),
    ("chocolate milk", "משקה שוקו"),
    ("condensed milk", "חלב מרוכז"),
    ("baby formula", "תרכובת מזון לתינוקות"),
    ("cottage cheese", "קוטג'"),
    ("yellow cheese", "גבינה צהובה"),
    ("white cheese", "גבינה לבנה"),
    ("cream cheese", "גבינת שמנת"),
    ("feta cheese", "פטה"),
    ("bulgarian cheese", "בולגרית"),
    ("goat cheese", "גבינת עיזים"),
    ("sour cream", "שמנת חמוצה"),
    ("whipping cream", "שמנת מתוקה"),
    ("ice cream", "גלידה"),
    ("peanut butter", "חמאת בוטנים"),
    ("chocolate spread", "ממרח שוקולד"),
    ("olive oil", "שמן זית"),
    ("canola oil", "שמן קנולה"),
    ("sunflower oil", "שמן חמניות"),
    ("soy sauce", "רוטב סויה"),
    ("tomato sauce", "רוטב עגבניות"),
    ("tomato paste", "רסק עגבניות"),
    ("chili sauce", "רוטב צילי"),
    ("maple syrup", "סירופ מייפל"),
    ("date syrup", "סילאן"),
    ("baking powder", "אבקת אפיה"),
    ("baking soda", "סודה לשתיה"),
    ("vanilla sugar", "סוכר וניל"),
    ("brown sugar", "סוכר חום"),
    ("bread crumbs", "פירורי לחם"),
    ("breadcrumbs", "פירורי לחם"),
    ("thai rice", "אורז תאילנדי"),
    ("basmati rice", "אורז בסמטי"),
    ("jasmine rice", "אורז יסמין"),
    ("rice cakes", "פריכיות אורז"),
    ("chicken breast", "חזה עוף"),
    ("chicken wings", "כנפי עוף"),
    ("ground beef", "בשר טחון"),
    ("minced meat", "בשר טחון"),
    ("ground meat", "בשר טחון"),
    ("sweet potatoes", "בטטה"),
    ("sweet potato", "בטטה"),
    ("green beans", "שעועית ירוקה"),
    ("white beans", "שעועית לבנה"),
    ("green peas", "אפונה"),
    ("french fries", "צ'יפס"),
    ("potato chips", "תפוצ'יפס"),
    ("cherry tomatoes", "עגבניות שרי"),
    ("cherry tomato", "עגבניות שרי"),
    ("black pepper", "פלפל שחור"),
    ("hot pepper", "פלפל חריף"),
    ("hot peppers", "פלפל חריף"),
    ("red pepper", "פלפל אדום"),
    ("red peppers", "פלפל אדום"),
    ("yellow pepper", "פלפל צהוב"),
    ("green pepper", "פלפל ירוק"),
    ("orange pepper", "פלפל כתום"),
    ("red onion", "בצל אדום"),
    ("red onions", "בצל אדום"),
    ("red cabbage", "כרוב אדום"),
    ("butternut squash", "דלורית"),
    ("green grapes", "ענבים ירוקים"),
    ("red grapes", "ענבים אדומים"),
    ("black grapes", "ענבים שחורים"),
    ("dish soap", "סבון כלים"),
    ("hand soap", "סבון ידיים"),
    ("laundry detergent", "אבקת כביסה"),
    ("fabric softener", "מרכך כביסה"),
    ("dishwasher tablets", "טבליות למדיח"),
    ("toilet paper", "נייר טואלט"),
    ("paper towels", "מגבות נייר"),
    ("paper towel", "מגבות נייר"),
    ("aluminum foil", "נייר אלומיניום"),
    ("baking paper", "נייר אפיה"),
    ("garbage bags", "שקיות אשפה"),
    ("trash bags", "שקיות אשפה"),
    ("wet wipes", "מגבונים"),
    ("baby wipes", "מגבונים"),
    ("body wash", "סבון רחצה"),
    ("shower gel", "ג'ל רחצה"),
    ("sanitary pads", "תחבושות"),
    ("dog food", "מזון לכלבים"),
    ("cat food", "מזון לחתולים"),
)
ENGLISH_WORD_ALIASES: tuple[tuple[str, str], ...] = (
    ("milk", "חלב"),
    ("eggs", "ביצים"),
    ("egg", "ביצים"),
    ("bread", "לחם"),
    ("rice", "אורז"),
    ("thai", "תאילנדי"),
    ("yogurt", "יוגורט"),
    ("yoghurt", "יוגורט"),
    ("cheese", "גבינה"),
    ("chicken", "עוף"),
    ("tomatoes", "עגבניות"),
    ("tomato", "עגבניה"),
    ("cucumbers", "מלפפונים"),
    ("cucumber", "מלפפון"),
    ("bananas", "בננות"),
    ("banana", "בננה"),
    ("pasta", "פסטה"),
    ("spaghetti", "ספגטי"),
    ("tuna", "טונה"),
    ("lentils", "עדשים"),
    ("butter", "חמאה"),
    ("water", "מים"),
    ("oil", "שמן"),
    ("sugar", "סוכר"),
    ("flour", "קמח"),
    ("coffee", "קפה"),
    ("turkish", "טורקי"),
    ("tea", "תה"),
    ("salt", "מלח"),
    ("chocolate", "שוקולד"),
    ("organic", "אורגני"),
    ("hummus", "חומוס"),
    ("tahini", "טחינה"),
    ("ketchup", "קטשופ"),
    ("mayonnaise", "מיונז"),
    ("honey", "דבש"),
    ("cornflakes", "קורנפלקס"),
    ("canola", "קנולה"),
    ("cream", "שמנת"),
    ("labneh", "לאבנה"),
    ("mozzarella", "מוצרלה"),
    ("parmesan", "פרמזן"),
    ("margarine", "מרגרינה"),
    ("pudding", "מעדן"),
    ("challah", "חלה"),
    ("pita", "פיתה"),
    ("pitas", "פיתות"),
    ("bun", "לחמניה"),
    ("buns", "לחמניות"),
    ("roll", "לחמניה"),
    ("rolls", "לחמניות"),
    ("cracker", "קרקר"),
    ("toast", "טוסט"),
    ("cookies", "עוגיות"),
    ("cookie", "עוגיות"),
    ("cake", "עוגה"),
    ("granola", "גרנולה"),
    ("cereal", "דגני בוקר"),
    ("oats", "שיבולת שועל"),
    ("oatmeal", "שיבולת שועל"),
    ("muesli", "מוזלי"),
    ("couscous", "קוסקוס"),
    ("quinoa", "קינואה"),
    ("bulgur", "בורגול"),
    ("noodles", "אטריות"),
    ("chickpeas", "גרגרי חומוס"),
    ("beans", "שעועית"),
    ("peas", "אפונה"),
    ("corn", "תירס"),
    ("turkey", "הודו"),
    ("beef", "בקר"),
    ("meat", "בשר"),
    ("schnitzel", "שניצל"),
    ("hamburger", "המבורגר"),
    ("burger", "המבורגר"),
    ("sausage", "נקניקיות"),
    ("sausages", "נקניקיות"),
    ("salami", "סלמי"),
    ("pastrami", "פסטרמה"),
    ("fish", "דג"),
    ("salmon", "סלמון"),
    ("sardines", "סרדינים"),
    ("tofu", "טופו"),
    ("falafel", "פלאפל"),
    ("potatoes", "תפוחי אדמה"),
    ("potato", "תפוחי אדמה"),
    ("onions", "בצל"),
    ("onion", "בצל"),
    ("garlic", "שום"),
    ("carrots", "גזר"),
    ("carrot", "גזר"),
    ("peppers", "פלפל"),
    ("pepper", "פלפל"),
    ("eggplant", "חציל"),
    ("eggplants", "חצילים"),
    ("zucchini", "קישוא"),
    ("lettuce", "חסה"),
    ("cabbage", "כרוב"),
    ("cauliflower", "כרובית"),
    ("broccoli", "ברוקולי"),
    ("spinach", "תרד"),
    ("mushrooms", "פטריות"),
    ("mushroom", "פטריות"),
    ("avocado", "אבוקדו"),
    ("parsley", "פטרוזיליה"),
    ("apples", "תפוחים"),
    ("apple", "תפוח"),
    ("pumpkin", "דלעת"),
    ("butternut", "דלורית"),
    ("beet", "סלק"),
    ("beets", "סלק"),
    ("beetroot", "סלק"),
    ("pears", "אגס"),
    ("grape", "ענבים"),
    ("clementine", "קלמנטינה"),
    ("clementines", "קלמנטינה"),
    ("mandarin", "קלמנטינה"),
    ("mandarins", "קלמנטינה"),
    ("grapefruit", "אשכולית"),
    ("pomelo", "פומלה"),
    ("lime", "ליים"),
    ("limes", "ליים"),
    ("peaches", "אפרסק"),
    ("nectarine", "נקטרינה"),
    ("nectarines", "נקטרינה"),
    ("apricot", "משמש"),
    ("apricots", "משמש"),
    ("plum", "שזיף"),
    ("plums", "שזיף"),
    ("cherry", "דובדבן"),
    ("cherries", "דובדבן"),
    ("persimmon", "אפרסמון"),
    ("persimmons", "אפרסמון"),
    ("kiwi", "קיווי"),
    ("mangoes", "מנגו"),
    ("mangos", "מנגו"),
    ("avocados", "אבוקדו"),
    ("pineapples", "אננס"),
    ("zucchinis", "קישוא"),
    ("oranges", "תפוזים"),
    ("orange", "תפוז"),
    ("lemons", "לימון"),
    ("lemon", "לימון"),
    ("grapes", "ענבים"),
    ("watermelon", "אבטיח"),
    ("melon", "מלון"),
    ("strawberries", "תות"),
    ("strawberry", "תות"),
    ("mango", "מנגו"),
    ("pineapple", "אננס"),
    ("peach", "אפרסק"),
    ("pear", "אגס"),
    ("pomegranate", "רימון"),
    ("dates", "תמרים"),
    ("raisins", "צימוקים"),
    ("olives", "זיתים"),
    ("olive", "זיתים"),
    ("pickles", "מלפפונים חמוצים"),
    ("almonds", "שקדים"),
    ("walnuts", "אגוזי מלך"),
    ("cashews", "קשיו"),
    ("peanuts", "בוטנים"),
    ("nuts", "אגוזים"),
    ("mustard", "חרדל"),
    ("vinegar", "חומץ"),
    ("jam", "ריבה"),
    ("sauce", "רוטב"),
    ("soup", "מרק"),
    ("pesto", "פסטו"),
    ("cinnamon", "קינמון"),
    ("paprika", "פפריקה"),
    ("cumin", "כמון"),
    ("turmeric", "כורכום"),
    ("yeast", "שמרים"),
    ("cocoa", "קקאו"),
    ("candy", "סוכריות"),
    ("candies", "סוכריות"),
    ("snack", "חטיף"),
    ("snacks", "חטיף"),
    ("popcorn", "פופקורן"),
    ("pretzels", "בייגלה"),
    ("chips", "צ'יפס"),
    ("juice", "מיץ"),
    ("cola", "קולה"),
    ("soda", "סודה"),
    ("beer", "בירה"),
    ("wine", "יין"),
    ("vodka", "וודקה"),
    ("whiskey", "ויסקי"),
    ("arak", "ערק"),
    ("shampoo", "שמפו"),
    ("conditioner", "מרכך"),
    ("soap", "סבון"),
    ("toothpaste", "משחת שיניים"),
    ("toothbrush", "מברשת שיניים"),
    ("deodorant", "דאודורנט"),
    ("razor", "סכין גילוח"),
    ("diapers", "חיתולים"),
    ("diaper", "חיתולים"),
    ("nappies", "חיתולים"),
    ("wipes", "מגבונים"),
    ("tissues", "ממחטות"),
    ("napkins", "מפיות"),
    ("bleach", "אקונומיקה"),
    ("detergent", "כביסה"),
    ("sponge", "ספוג"),
    ("batteries", "סוללות"),
    ("candles", "נרות"),
    ("frozen", "קפוא"),
    ("sliced", "פרוס"),
)
# Brands, as the catalogue spells them.
ENGLISH_BRAND_ALIASES: tuple[tuple[str, str], ...] = (
    ("osem", "אסם"),
    ("tnuva", "תנובה"),
    ("strauss", "שטראוס"),
    ("elite", "עלית"),
    ("tara", "טרה"),
    ("yotvata", "יטבתה"),
    ("palmolive", "פלמוליב"),
    ("bamba", "במבה"),
    ("bissli", "ביסלי"),
    ("achla", "אחלה"),
    ("emek", "עמק"),
    ("telma", "תלמה"),
    ("sugat", "סוגת"),
    ("wissotzky", "ויסוצקי"),
    ("nescafe", "נסקפה"),
    ("sprite", "ספרייט"),
    ("fanta", "פנטה"),
    ("pepsi", "פפסי"),
    ("barilla", "ברילה"),
    ("starkist", "סטארקיסט"),
    ("heinz", "היינץ"),
    ("nutella", "נוטלה"),
    ("colgate", "קולגייט"),
    ("huggies", "האגיס"),
    ("pampers", "פמפרס"),
    ("fairy", "פיירי"),
    ("danone", "דנונה"),
    ("milky", "מילקי"),
    ("prigat", "פריגת"),
)
# Hebrew brand spellings the model makes up, and the catalogue's spelling. Only
# for spellings no product uses as a word: the correction replaces the query's
# word. Searching the wrong spelling as well would add false matches, since
# names are matched on parts of words and without ו and י: "אליט" is found
# inside "אלטרנטיב" and "קואליטה".
HEBREW_BRAND_CORRECTIONS: tuple[tuple[str, str], ...] = (
    ("אליט", "עלית"),
    ("אלית", "עלית"),
)
# Plural endings, and the other endings the same word takes in product names:
# "חיתולים" is also "חיתולי לילה", "בננות" also "בננה".
PLURAL_ENDINGS = {"ים": "(ים|י)", "ות": "(ות|ה|ת)"}
MIN_STEM_LENGTH = 3
# Letters written differently at the end of a word.
FINAL_LETTERS = {"נ": "ן", "מ": "ם", "צ": "ץ", "פ": "ף", "כ": "ך"}
# Written or left out in the same word: "קוטג'" and "קוטג".
QUOTE_MARKS = "'`\"׳״"
# Searches of one word that the catalogue writes in another way. "תפוחים"
# alone finds juice and potatoes ("תפוחי אדמה"); the fruit is "תפוח עץ".
HEBREW_SYNONYMS = {"תפוחים": "תפוח עץ", "תפוח": "תפוח עץ", "ריבה": "ריבת", "חיתול": "חיתולים"}
# Left out of many names next to a brand: Palmolive dish soap is "פלמוליב
# לכלים לימון". Only dropped when two other Hebrew words remain.
GENERIC_PRODUCT_WORDS = frozenset({"סבון", "נוזל"})
HEBREW_CHAR_RE = re.compile(r"[\u0590-\u05FF]")
# Characters that end a word in a product name (PostgreSQL regex class).
WORD_BOUNDARY = "[^א-תa-zA-Z]"
LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
# Words that describe a product: in "אסם ספגטי" the product is the spaghetti.
DESCRIBING_WORDS = frozenset(hebrew for _, hebrew in ENGLISH_BRAND_ALIASES) | {
    "אורגני", "טורקי", "תאילנדי", "קפוא", "פרוס",
}
LETTER_RE = re.compile(r"[A-Za-z\u05D0-\u05EA]")
UNIT_NORMALIZERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*l(?:iter|itre)?s?\b", re.IGNORECASE), r"\1 ל"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*kg\b", re.IGNORECASE), r"\1 ק"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*kilograms?\b", re.IGNORECASE), r"\1 ק"),
    # The catalogue writes grams and millilitres many ways (80ג, 80 גר, 80 גרם,
    # 750 מל), so only the number is kept.
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:g|gr|grams?|ml)\b", re.IGNORECASE), r"\1"),
)


def _plural_stem(token: str) -> str | None:
    """A Hebrew plural without its ending ("חיתולים" -> "חיתול"), None for other words."""

    for ending in PLURAL_ENDINGS:
        stem = token.removesuffix(ending)
        if stem != token and len(stem) >= MIN_STEM_LENGTH:
            return stem
    return None


def _token_pattern(token: str) -> str:
    return SEARCH_PATTERN_TEMPLATE.format(term=token)


def match_patterns(patterns: list[str]) -> list[str]:
    """The patterns to match names with: plurals also find the word's other forms.

    "%חיתולים%" becomes "%חיתול%", which finds "חיתולי לילה". A stem that is
    short without ו and י stays whole: "ביצ" would find onions ("בצל").
    """

    widened = []
    for pattern in patterns:
        stem = _plural_stem(pattern.strip("%"))
        if stem is None or len(re.sub("[וי]", "", stem)) < MIN_STEM_LENGTH:
            widened.append(pattern)
        elif stem[-1] in FINAL_LETTERS and len(stem) > MIN_STEM_LENGTH:
            # "מלפפונים" -> "מלפפו_", which finds "מלפפון".
            widened.append(_token_pattern(stem[:-1] + "_"))
        else:
            widened.append(_token_pattern(stem))
    return widened


def _word_regex(word: str) -> str:
    """One word as a regex: a plural in all its forms, quote marks optional."""

    stem = _plural_stem(word)
    if stem and stem[-1] in FINAL_LETTERS:
        stem = f"{re.escape(stem[:-1])}[{stem[-1]}{FINAL_LETTERS[stem[-1]]}]"
    elif stem:
        stem = re.escape(stem)
    if stem is None:
        regex = re.escape(word.strip(QUOTE_MARKS) or word)
    else:
        regex = stem + PLURAL_ENDINGS["ים" if word.endswith("ים") else "ות"]
    return re.sub(f"[{QUOTE_MARKS}]", f"[{QUOTE_MARKS}]?", regex)


def build_search_patterns(term: str) -> list[list[str]]:
    """ILIKE pattern sets for one product query, from specific to broader.

    A product matches a set when its name matches every pattern in it, so the
    words can come in any order: "ספגטי אסם 500" finds "פסטה ספגטי מס 8 500
    גרם-אסם". The tool tries each set in turn and stops at the first with
    results:

    1. every word, in any order;
    2. without pack/unit filler words (יחידות, units...);
    3. without Latin words (a brand with no Hebrew alias, "1L");
    4. the Hebrew words only, without sizes and numbers.

    Names often leave out a generic word ("סבון", soap): with two more words to
    go by, sets without it are tried too.

    The exact phrase is not a set of its own: "קפה טורקי עלית" would stop at a
    55 g pack sold in 3 chains and never reach "קפה טורקי 200 גרם עלית", sold
    in 10. Names with the exact phrase are listed first instead
    (search_rank_patterns).
    """

    sets: list[list[str]] = []

    def add(tokens: list[str]) -> None:
        # A set of sizes alone ("3%", "500") matches unrelated products.
        if not any(LETTER_RE.search(token) for token in tokens):
            return
        patterns = [_token_pattern(token) for token in tokens]
        if patterns not in sets:
            sets.append(patterns)

    tokens = term.split()
    add(tokens)
    if len(tokens) > 1:
        significant = [t for t in tokens if t.casefold() not in SEARCH_FILLER_TOKENS]
        add(significant)
        add([t for t in significant if not LATIN_CHAR_RE.search(t)])
        hebrew = [t for t in significant if HEBREW_CHAR_RE.search(t) and len(t) > 1]
        specific = [t for t in hebrew if t not in GENERIC_PRODUCT_WORDS]
        if len(specific) > 1 and specific != hebrew:
            add([t for t in significant if t not in GENERIC_PRODUCT_WORDS])
        add(hebrew)
        if len(specific) > 1:
            add(specific)
    return sets


def search_rank_patterns(patterns: list[str]) -> tuple[str, str, str]:
    """Regexes for FIND_PRODUCTS_SQL's order: word stands alone, phrase, word starts the name.

    The word is the first Hebrew token of the patterns that is not a brand or a
    describing word (the product noun: "חלב" in ["%חלב%", "%3%%"]), or the
    first token when none is Hebrew. A
    word boundary is any character that is not a Hebrew or Latin letter, so
    "חלב" stands alone in "חלב 3%" and "שוקולד חלב" but not in "חלבה" or
    "סחלב". The phrase is all the words together, in the order searched.
    """

    tokens = [
        word
        for pattern in patterns
        for part in pattern.split("%")
        for word in part.split()
    ]
    hebrew = [token for token in tokens if HEBREW_CHAR_RE.search(token)]
    products = [token for token in hebrew if token not in DESCRIBING_WORDS]
    word = _word_regex((products or hebrew or tokens or [""])[0])
    return (
        f"(^|{WORD_BOUNDARY}){word}($|{WORD_BOUNDARY})",
        " +".join(_word_regex(token) for token in tokens),
        f"^{word}($|{WORD_BOUNDARY})",
    )


def localize_search_terms(term: str) -> list[str]:
    """Return search variants: the query, then with Latin words and units in Hebrew.

    Catalogue names are Hebrew, so "milk 3% 1L" also becomes "חלב 3% 1 ל",
    and "Osem spaghetti" becomes "אסם ספגטי". A Hebrew query with a Latin
    unit ("חלב 3% 1L") gets the unit translated too. A misspelled Hebrew brand
    is corrected in every variant.
    """

    variants: list[str] = []

    def add(candidate: str) -> None:
        cleaned = " ".join(candidate.split()).strip()
        if cleaned and cleaned not in variants:
            variants.append(cleaned)

    for misspelled, spelling in HEBREW_BRAND_CORRECTIONS:
        term = re.sub(rf"\b{misspelled}\b", spelling, term)
    add(term)
    if not LATIN_CHAR_RE.search(term):
        return variants

    localized = term
    for pattern, replacement in UNIT_NORMALIZERS:
        localized = pattern.sub(replacement, localized)
    for english, hebrew in ENGLISH_PHRASE_ALIASES + ENGLISH_WORD_ALIASES + ENGLISH_BRAND_ALIASES:
        localized = re.sub(
            rf"\b{re.escape(english)}\b", hebrew, localized, flags=re.IGNORECASE
        )
    add(localized)
    return variants


def iter_search_patterns(term: str) -> list[list[str]]:
    """Every pattern set to try for a query: each variant's sets, in order.

    An English query is tried in Hebrew first: "milk" as written finds "NOT MILK".
    """

    sets: list[list[str]] = []
    variants = localize_search_terms(term)
    if not LATIN_CHAR_RE.search(variants[-1]):
        variants.reverse()
    variants = [HEBREW_SYNONYMS[v] for v in variants if v in HEBREW_SYNONYMS] + variants
    for variant in variants:
        for patterns in build_search_patterns(variant):
            if patterns not in sets:
                sets.append(patterns)
    return sets


class ProductDatabase(Protocol):
    """What the search needs from AsyncGroceryDatabase."""

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]: ...


async def search_products_with_prices(database: ProductDatabase, term: str, limit: int) -> list[tuple[Any, ...]]:
    """Up to `limit` products for the web app, best match first (rows of SEARCH_PRODUCTS_WITH_PRICES_SQL).

    Unlike the chat tool, which stops at the first pattern set that finds a
    comparable product, the list is filled up with the broader sets' products.
    A search for a fruit or vegetable starts with the fresh ones.
    """

    found: dict[int, tuple[Any, ...]] = {}
    fresh = fresh_produce_search(localize_search_terms(term))
    if fresh:
        rows = await database.fetch_all(queries.SEARCH_FRESH_PRODUCE_SQL, (FRESH_PRICE_DAYS, *fresh, MAX_FRESH_ROWS))
        named = [row for row in map(price_where_named_so, rows) if row]
        found = {row[0]: row for row in fresh_first(named, max(1, round(limit * FRESH_SHARE)))}
    for patterns in iter_search_patterns(term):
        rows = await database.fetch_all(
            queries.SEARCH_PRODUCTS_WITH_PRICES_SQL, (match_patterns(patterns), *search_rank_patterns(patterns), limit)
        )
        for row in rows:
            found.setdefault(row[0], row)
        if len(found) >= limit:
            break
    if LATIN_CHAR_RE.search(term) and len(found) < limit:
        words = [rf"\m{re.escape(word)}" for word in term.split()]
        for row in await database.fetch_all(queries.SEARCH_ENGLISH_NAMES_SQL, (words, limit)):
            found.setdefault(row[0], row)
    return list(found.values())[:limit]


async def product_by_code(database: ProductDatabase, item_code: int) -> tuple[Any, ...] | None:
    """The product with this barcode; fresh produce with the prices of every chain that sells it."""

    rows = await database.fetch_all(queries.PRODUCT_BY_CODE_SQL, (item_code,))
    if rows and fresh_produce_search([rows[0][1] or ""]):
        fresh = await database.fetch_all(queries.FRESH_PRODUCE_BY_CODE_SQL, (FRESH_PRICE_DAYS, item_code))
        return (price_where_named_so(fresh[0]) if fresh else None) or rows[0]
    return rows[0] if rows else None
