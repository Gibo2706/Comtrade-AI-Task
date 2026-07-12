from __future__ import annotations

import unicodedata


_SERBIAN_CYRILLIC_TO_LATIN = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "đ",
        "е": "e", "ж": "ž", "з": "z", "и": "i", "ј": "j", "к": "k",
        "л": "l", "љ": "lj", "м": "m", "н": "n", "њ": "nj", "о": "o",
        "п": "p", "р": "r", "с": "s", "т": "t", "ћ": "ć", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "č", "џ": "dž", "ш": "š",
        "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ђ": "Đ",
        "Е": "E", "Ж": "Ž", "З": "Z", "И": "I", "Ј": "J", "К": "K",
        "Л": "L", "Љ": "Lj", "М": "M", "Н": "N", "Њ": "Nj", "О": "O",
        "П": "P", "Р": "R", "С": "S", "Т": "T", "Ћ": "Ć", "У": "U",
        "Ф": "F", "Х": "H", "Ц": "C", "Ч": "Č", "Џ": "Dž", "Ш": "Š",
    }
)


def transliterate_serbian_cyrillic(value: str) -> str:
    """Return Serbian Cyrillic text in Latin script without changing other text."""

    return value.translate(_SERBIAN_CYRILLIC_TO_LATIN)


def fold_diacritics(value: str) -> str:
    """Remove combining diacritics while preserving letters and word boundaries."""

    # Serbian đ/Đ does not decompose under Unicode NFKD, so handle it before
    # stripping combining marks from č, ć, š and ž.
    decomposed = unicodedata.normalize(
        "NFKD", value.translate(str.maketrans({"đ": "dj", "Đ": "Dj"}))
    )
    return "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
