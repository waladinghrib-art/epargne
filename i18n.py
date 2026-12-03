"""Tiny translation layer: one JSON file per language in translations/."""
import json
from decimal import Decimal
from pathlib import Path

# code -> name shown in the language switcher (each in its own language)
# "aeb" is the ISO 639-3 code of Tunisian Arabic.
LANGUAGES = {"fr": "Français", "en": "English", "aeb": "Deerje Tounsíe"}
DEFAULT_LANGUAGE = "aeb" 

_FOLDER = Path(__file__).parent / "translations"
TEXTS = {
    code: json.loads((_FOLDER / f"{code}.json").read_text(encoding="utf-8"))
    for code in LANGUAGES
}


def translate(lang, key, **values):
    """Text for `key` in `lang`; falls back to French, then to the key itself."""
    text = TEXTS.get(lang, {}).get(key)
    if text is None:
        text = TEXTS[DEFAULT_LANGUAGE].get(key, key)
    return text.format(**values) if values else text


def format_number(value, lang, decimals=3):
    """1234.5 -> '1 234,500' (fr) or '1,234.500' (en, aeb)."""
    text = f"{Decimal(value):,.{decimals}f}"  # 1,234.500
    if lang == "fr":
        text = text.replace(",", " ").replace(".", ",")
    return text
