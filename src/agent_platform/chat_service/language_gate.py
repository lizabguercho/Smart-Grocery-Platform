"""Decide, before the model runs, whether a message is in a supported language.

The chat answers English and Hebrew only. A message in any other language gets
`UNSUPPORTED_LANGUAGE_REPLY` from code, without calling the model. The model's
prompt does not carry that sentence: when it did, the model also used it to
turn down English questions it could not answer (weather, investing, price
trends), because the fixed sentence was the easiest way out.

- Any Hebrew letter: supported (Hebrew, or Hebrew mixed with English).
- Mostly letters of another script (Cyrillic, Arabic, CJK...): not supported.
- Latin letters: a message is refused when it has more words of other
  languages than English words ("Merci beaucoup", "Waar is melk het
  goedkoopst?"). A message of three words or more is also refused when under
  a third of its words are English and it has accented letters English does
  not use (é, ü, ñ, ł, ş...), which catches sentences in languages the word
  lists do not cover. Otherwise it is supported.

Product and brand names are not a language. A bare name ("Bamba", "Osem
spaghetti") or a brand list ("Bamba Bissli Pringles") has no words from the
lists below and no accents, so it reaches the model, which answers it in
English.

No language-detection library is used: on short messages they mistake brand
names for languages ("Bamba" as Indonesian), and the one tried added 92 MB.
"""

from __future__ import annotations

import re

MIN_WORDS_FOR_ACCENTS = 3
MIN_ENGLISH_SHARE = 1 / 3

WORD = re.compile(r"[^\W\d_]+")


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Common English words, excluding ones that are also common in other Latin-script
# languages ("a", "in", "do", "me", "die", "am", "de").
ENGLISH_WORDS = _words(
    """
    the an is are was be of for to on at and or with from by what which where when
    who how why much many does did can could would should will i you we my your it
    this that these those there here please any some all each per than vs not no
    yes ok okay thanks thank hi hello get need want buy cost costs price prices
    cheap cheaper cheapest compare comparison total basket chain chains store
    stores shop supermarket supermarkets list ingredients milk bread eggs rice
    cheese coffee sorry great now about also more less
    """
)

# Words of other Latin-script languages that are not English words: function
# words, greetings and politeness, and common grocery words. Articles and words
# that are also brand names or English words are left out ("la", "il", "con",
# "para", "dove", "costa", "favor"), so "Dove shampoo" or "La Vache Qui Rit"
# still reaches the model. test_language_gate.py checks new words against an
# English dictionary.
OTHER_LANGUAGE_WORDS = _words(
    """
    los las es está están más cuánto cuesta dónde donde qué por
    hola gracias buenos buenas adiós leche huevos queso barato
    les du des où est combien coûte moins cher avec dans sont et
    bonjour bonsoir merci beaucoup plaît salut oui lait oeufs œufs fromage
    gli quanto meno più che di della sono
    ciao grazie prego buongiorno uova formaggio
    onde é mais barata custa obrigado obrigada olá ovos
    der das und ist wie viel kostet bei wo welcher welche günstigsten günstig
    hallo danke bitte schön guten ja nein milch eier käse brot
    het een waar hoeveel kost goedkoop goedkoper goedkoopst melk kaas
    eieren bedankt alstublieft hoi zijn bij
    hvor er och vad tack hej billigst billig mjölk ost
    gdzie jest ile dziękuję mleko tanie najtańsze
    nerede ne kadar teşekkürler süt ucuz
    unde este ieftin cel mana berapa harga murah
    saan nasaan magkano ang ng mga salamat po opo ba kumusta paano alin
    gatas tinapay itlog bigas mura pinakamura presyo tindahan bumili kailangan
    ubi kiitos paljon terima kasih takk tak děkuji köszönöm mulțumesc
    """
)


def _is_hebrew(char: str) -> bool:
    return "֐" <= char <= "׿"


def _is_latin(char: str) -> bool:
    return char.isascii() or "À" <= char <= "ɏ"


def is_supported_language(message: str) -> bool:
    """True unless the message is in a language other than English or Hebrew."""

    letters = [char for char in message if char.isalpha()]
    if not letters or any(_is_hebrew(char) for char in letters):
        return True
    latin = sum(_is_latin(char) for char in letters)
    if latin * 2 < len(letters):
        return False

    words = [word.lower() for word in WORD.findall(message)]
    english = sum(word in ENGLISH_WORDS for word in words)
    other = sum(word in OTHER_LANGUAGE_WORDS for word in words)
    if other > english:
        return False
    if len(words) < MIN_WORDS_FOR_ACCENTS or english >= len(words) * MIN_ENGLISH_SHARE:
        return True
    return not any(not char.isascii() for char in letters)
