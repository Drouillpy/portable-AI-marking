"""
langue.py - Language of the kit's messages / langue des messages du kit.

English by default. The window passes the chosen language in the
MARQUAGE_LANGUE environment variable ("en" or "fr"); otherwise the
"langue" value saved in app/reglages.json is used.

Usage : from langue import T ;  T("texte francais", "English text")
"""

import json
import os
from pathlib import Path


def _langue():
    v = os.environ.get("MARQUAGE_LANGUE", "").strip().lower()
    if v not in ("en", "fr"):
        try:
            reglages = Path(__file__).resolve().parent / "reglages.json"
            v = str(json.loads(reglages.read_text(encoding="utf-8-sig")).get("langue", "")).lower()
        except (OSError, ValueError, AttributeError):
            v = ""
    return v if v in ("en", "fr") else "en"


LANGUE = _langue()


def T(fr, en):
    """Renvoie le texte dans la langue choisie / returns the text in the chosen language."""
    return fr if LANGUE == "fr" else en
