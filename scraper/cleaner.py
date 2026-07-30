"""
cleaner.py
==========
Takes raw dictionaries from parser.py and applies a cleaning / validation
pipeline before records reach storage.

Responsibilities
----------------
- Type coercion and normalisation (prices, strings, booleans)
- Missing-value handling (sentinel values vs. None, defaults)
- Field validation with warnings (negative prices, empty titles, etc.)
- Returns a clean dataclass-style dict that matches the output schema
"""

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# ── Output schema  ────────────────────────────────────────────────────────────
# This is the canonical field list for every stored record.
SCHEMA_FIELDS = (
    "title",
    "url",
    "category",
    "rating",          # int 1-5
    "price_gbp",       # float, excl. tax (the displayed price)
    "price_excl_tax_gbp",
    "price_incl_tax_gbp",
    "tax_gbp",
    "in_stock",        # bool
    "stock_quantity",  # int or None
    "upc",
    "num_reviews",
    "description",
    "image_url",
    "scraped_at",      # ISO-8601 timestamp added later by storage
)


def _coerce_str(value) -> str:
    """Convert any value to a clean stripped string."""
    if value is None:
        return ""
    return str(value).strip()


def _coerce_float(value, field: str) -> Optional[float]:
    """Coerce to float; warn and return None on failure."""
    if value is None:
        return None
    try:
        f = float(value)
        if f < 0:
            logger.warning("Negative value for '%s': %s – keeping as-is", field, f)
        return f
    except (ValueError, TypeError):
        logger.warning("Cannot coerce '%s' to float for field '%s'", value, field)
        return None


def _coerce_int(value, field: str, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        logger.warning("Cannot coerce '%s' to int for field '%s'", value, field)
        return default


def _coerce_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "out of stock", "")
    return bool(value)


def _validate_title(title: str, url: str) -> str:
    if not title:
        logger.warning("Empty title for URL: %s", url)
    return title


def _validate_rating(rating: Optional[int]) -> Optional[int]:
    if rating is not None and rating not in range(1, 6):
        logger.warning("Rating out of range [1-5]: %s – setting to None", rating)
        return None
    return rating


def _sanitise_description(desc: str) -> str:
    """Remove the '...more' suffix that books.toscrape appends."""
    return re.sub(r"\s*\.\.\.more\s*$", "", desc).strip()


# ── Public API ────────────────────────────────────────────────────────────────

def clean_record(raw: dict) -> dict:
    """
    Accept a raw dict from parse_detail_page() and return a clean record.

    Every field in SCHEMA_FIELDS is guaranteed to be present (possibly None).
    """
    url = _coerce_str(raw.get("url"))

    cleaned = {
        "title": _validate_title(_coerce_str(raw.get("title")), url),
        "url": url,
        "category": _coerce_str(raw.get("category")),
        "rating": _validate_rating(raw.get("rating")),
        "price_gbp": _coerce_float(raw.get("price_gbp"), "price_gbp"),
        "price_excl_tax_gbp": _coerce_float(
            raw.get("price_excl_tax_gbp"), "price_excl_tax_gbp"
        ),
        "price_incl_tax_gbp": _coerce_float(
            raw.get("price_incl_tax_gbp"), "price_incl_tax_gbp"
        ),
        "tax_gbp": _coerce_float(raw.get("tax_gbp"), "tax_gbp"),
        "in_stock": _coerce_bool(raw.get("in_stock", False)),
        "stock_quantity": (
            _coerce_int(raw.get("stock_quantity"), "stock_quantity")
            if raw.get("stock_quantity") is not None
            else None
        ),
        "upc": _coerce_str(raw.get("upc")),
        "num_reviews": _coerce_int(raw.get("num_reviews"), "num_reviews"),
        "description": _sanitise_description(_coerce_str(raw.get("description"))),
        "image_url": _coerce_str(raw.get("image_url")),
        "scraped_at": None,   # filled by storage layer
    }

    # Sanity: if no excl-tax price but main price exists, use main price
    if cleaned["price_excl_tax_gbp"] is None and cleaned["price_gbp"] is not None:
        cleaned["price_excl_tax_gbp"] = cleaned["price_gbp"]

    return cleaned
