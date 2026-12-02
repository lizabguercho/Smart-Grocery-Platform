"""The code check that answers other-language messages before the model runs."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.agent_platform.chat_service.language_gate import (
    OTHER_LANGUAGE_WORDS,
    is_supported_language,
)

ENGLISH_DICTIONARY = Path("/usr/share/dict/words")

# Words in OTHER_LANGUAGE_WORDS that the dictionary (Webster's 1934, on macOS)
# also lists. Each was checked by hand: archaic or rare English, not a word a
# shopper writes, and not a brand name sold in Israel.
REVIEWED_DICTIONARY_WORDS = frozenset(
    [
        "alin",
        "ba",
        "brot",
        "cel",
        "che",
        "cuesta",
        "das",
        "della",
        "di",
        "er",
        "es",
        "het",
        "hoi",
        "ist",
        "jest",
        "las",
        "les",
        "mana",
        "milch",
        "mura",
        "ne",
        "och",
        "po",
        "saan",
        "tack",
        "ubi",
        "unde",
        "waar",
        "wo",
    ]
)

SUPPORTED = [
    "Where is Tnuva milk 3% 1L cheapest?",
    "Should I invest in Shufersal stock?",
    "What's the weather in Tel Aviv tomorrow?",
    "Give me a recipe for shakshuka.",
    "Sorry. Where is milk cheapest?",
    "איפה הכי זול חלב?",
    "Where is קוטג' תנובה cheapest?",
    "איפה הכי זול Coca Cola 1.5L?",
    # Bare product and brand names are not a language.
    "Bamba",
    "Osem spaghetti",
    "Bamba Bissli Pringles Nutella",
    "Pasta Barilla Penne Rigate",
    "Coca Cola Bamba Bissli",
    "Is Bamba cheaper at Victory?",
    "Vitamin C",
    "Thanks!",
    "Müller yogurt price",
    "Where can I get a café latte?",
    # Brand names and dishes that are also words of other languages.
    "Dove shampoo",
    "Costa coffee",
    "La Vache Qui Rit",
    "Il Fornaio pasta",
    "chili con carne",
    "Price for item 7290000000001?",
    "",
    "12 3 ₪",
]

UNSUPPORTED = [
    "¿Dónde está más barata la leche?",
    "Где дешевле молоко?",
    "Où le lait est-il le moins cher ?",
    "Welcher Supermarkt ist am günstigsten?",
    "Ubi lac vilissimum est?",
    "Quanto costa il pane da Rami Levy?",
    "أين الحليب أرخص؟",
    "Onde o arroz é mais barato?",
    "Et à Victory, c'est combien ?",
    "Gdzie jest najtańsze mleko?",
    # Short phrases and sentences that share a word with English.
    "Merci beaucoup",
    "Gracias",
    "Danke schön",
    "Grazie",
    "Leche",
    "Waar is melk het goedkoopst?",
    "Is melk goedkoper bij Rami Levy?",
    "Terima kasih",
    # Languages outside the word lists, caught by their accented letters.
    "Kde je nejlevnější mléko?",
    "Hol a legolcsóbb tej?",
    # Tagalog.
    "Saan pinakamura ang gatas?",
    "Magkano ang tinapay sa Shufersal?",
    "Salamat po",
]


@pytest.mark.parametrize("message", SUPPORTED)
def test_english_hebrew_and_product_names_reach_the_model(message: str) -> None:
    assert is_supported_language(message)


@pytest.mark.parametrize("message", UNSUPPORTED)
def test_other_languages_are_refused(message: str) -> None:
    assert not is_supported_language(message)


@pytest.mark.skipif(
    not ENGLISH_DICTIONARY.exists(), reason="no English word list on this system"
)
def test_other_language_words_are_not_english_words() -> None:
    """A foreign-word entry that is also English would refuse English shoppers.

    "dove" and "costa" were on the list once and refused "Dove shampoo" and
    "Costa coffee". A word the dictionary also knows must be reviewed and
    added to REVIEWED_DICTIONARY_WORDS, or left out.
    """

    english = {
        line.strip().lower() for line in ENGLISH_DICTIONARY.read_text().splitlines()
    }
    assert OTHER_LANGUAGE_WORDS & english <= REVIEWED_DICTIONARY_WORDS
