"""Recognise loose produce that several growers sell under different barcodes.

A Maggi tomato has one barcode per grower, so a search lists it many times,
each with prices in one or two chains. Products are treated as the same only
when both rules hold:

1. They are sold by weight, priced per kilogram. A packed box has a price for
   the whole box, so it never joins the loose ones.
2. Their names have the same words, apart from singular or plural, word order
   and words about packing. "אורגני" (organic) or "פרימיום" stays a difference.
"""

from __future__ import annotations

import re

KILOGRAM = "קילו"
# Words about packing or marketing, not about what the product is.
_NOISE_PHRASES = ("טעם ישראלי",)
_NOISE_WORDS = frozenset({"ארוז", "ארוזה", "ארוזות", "ארוזים", "שקיל", "שקילה", "תפזורת", "במשקל", "ק", "קג"})
_FINAL_LETTERS = str.maketrans("ךםןףץ", "כמנפצ")
_ENDINGS = ("ות", "ימ", "ה", "י")
_MIN_STEM_LENGTH = 3


def is_priced_per_kilogram(unit_qty: str | None, unit_of_measure: str | None, is_weighted: bool | None) -> bool:
    """True when the chains' files say the product is weighed and its price is for a kilogram."""

    return bool(is_weighted) and any(KILOGRAM in (text or "") for text in (unit_qty, unit_of_measure))


def same_product_key(name: str | None) -> str | None:
    """The same text for names that mean the same loose product; None when no word is left."""

    text = name or ""
    for phrase in _NOISE_PHRASES:
        text = text.replace(phrase, " ")
    text = re.sub(r"[\"'׳״]", "", text)
    words = (word for word in re.findall(r"\w+", text) if word not in _NOISE_WORDS)
    return " ".join(sorted({_stem(word) for word in words})) or None


def _stem(word: str) -> str:
    word = word.translate(_FINAL_LETTERS)
    for ending in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= _MIN_STEM_LENGTH:
            return word[: -len(ending)]
    return word
