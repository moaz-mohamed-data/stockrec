"""Small parsing helpers for messy ERP exports.

ERP exports (SAP in particular) have habits that break naive CSV code:
material numbers padded with leading zeros, negative numbers with a trailing
minus sign ("5-"), and thousands separators that differ by locale.
"""

from __future__ import annotations

import re

_THOUSANDS_COMMA = re.compile(r"^\d{1,3}(,\d{3})+$")
_THOUSANDS_DOT = re.compile(r"^\d{1,3}(\.\d{3})+$")


def normalize_sku(raw: str) -> str:
    """Trim, upper-case, and drop leading zeros from all-digit material numbers.

    "000000000012345" -> "12345", " ab-100 " -> "AB-100". Codes that contain
    letters keep their zeros, because "0A1" and "A1" can be different items.
    """
    sku = (raw or "").strip().upper()
    if sku.isdigit():
        sku = sku.lstrip("0") or "0"
    return sku


def parse_qty(raw: str) -> float:
    """Parse a quantity string into a float.

    Handles "1,234.5", "1.234,5", "12,5", SAP trailing minus ("5-") and
    surrounding whitespace. Raises ValueError on anything else.
    """
    text = (raw or "").strip().replace(" ", "")
    if not text:
        raise ValueError("empty quantity")

    negative = False
    if text.endswith("-"):
        negative = True
        text = text[:-1]
    elif text.startswith("-"):
        negative = True
        text = text[1:]

    if "," in text and "." in text:
        # The separator that appears last is the decimal mark.
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", "") if _THOUSANDS_COMMA.match(text) else text.replace(",", ".")
    elif _THOUSANDS_DOT.match(text) and text.count(".") > 1:
        text = text.replace(".", "")

    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"not a number: {raw!r}") from exc
    return -value if negative else value
