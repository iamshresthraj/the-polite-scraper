"""
parser.py
=========
Parses HTML pages from books.toscrape.com and extracts structured data.

Two entry points:
  - parse_listing_page(html, base_url) → list of (title, detail_url) stubs
  - parse_detail_page(html, url)       → one fully-populated BookRecord dict
"""

import re
import logging
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ── Word → integer for star ratings ──────────────────────────────────────────
_RATING_MAP = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _clean(text: Optional[str]) -> str:
    """Strip whitespace and normalise Unicode spaces."""
    if text is None:
        return ""
    return " ".join(text.split())


def _parse_price(raw: str) -> Optional[float]:
    """Convert '£51.77' → 51.77, return None on failure."""
    match = re.search(r"[\d.,]+", raw.replace(",", ""))
    if match:
        try:
            return float(match.group())
        except ValueError:
            pass
    return None


def _parse_stock(raw: str) -> tuple[bool, Optional[int]]:
    """
    Return (in_stock: bool, quantity: int | None).

    Examples
    --------
    'In stock (22 available)' → (True, 22)
    'In stock'                → (True, None)
    'Out of stock'            → (False, None)
    """
    text = raw.strip().lower()
    in_stock = "out of stock" not in text
    match = re.search(r"\((\d+)\s+available\)", text)
    quantity = int(match.group(1)) if match else None
    return in_stock, quantity


def _parse_rating(tag) -> Optional[int]:
    """Extract numeric rating from a <p class='star-rating Three'> tag."""
    if tag is None:
        return None
    for cls in tag.get("class", []):
        val = _RATING_MAP.get(cls.lower())
        if val is not None:
            return val
    return None


# ── Public: listing page ──────────────────────────────────────────────────────

def parse_listing_page(html: str, base_url: str) -> tuple[list[dict], Optional[str]]:
    """
    Parse a category/index listing page.

    Returns
    -------
    books : list[dict]
        Each dict contains keys: title, detail_url, price, rating,
        in_stock, image_url  (the fields visible on the listing).
    next_url : str | None
        Absolute URL of the next page, or None if this is the last page.
    """
    soup = _soup(html)
    books: list[dict] = []

    for article in soup.select("article.product_pod"):
        # Title (full, from <a title="...">)
        a_tag = article.select_one("h3 > a")
        title = _clean(a_tag.get("title") if a_tag else None)

        # Detail URL (resolve relative path)
        href = a_tag.get("href", "") if a_tag else ""
        detail_url = urljoin(base_url, href)

        # Price
        price_tag = article.select_one("p.price_color")
        price_raw = _clean(price_tag.get_text()) if price_tag else ""
        price = _parse_price(price_raw)

        # Rating
        rating_tag = article.select_one("p.star-rating")
        rating = _parse_rating(rating_tag)

        # In-stock flag (listing page only shows "In stock" / "Out of stock")
        avail_tag = article.select_one("p.availability")
        in_stock = True
        if avail_tag:
            in_stock, _ = _parse_stock(avail_tag.get_text())

        # Thumbnail image
        img_tag = article.select_one("img")
        img_src = img_tag.get("src", "") if img_tag else ""
        image_url = urljoin(base_url, img_src)

        books.append(
            {
                "title": title,
                "detail_url": detail_url,
                "price_gbp": price,
                "rating": rating,
                "in_stock": in_stock,
                "image_url": image_url,
            }
        )

    # Next page link
    next_li = soup.select_one("li.next > a")
    next_url: Optional[str] = None
    if next_li:
        next_url = urljoin(base_url, next_li.get("href", ""))

    logger.debug("Listing page: %d books, next=%s", len(books), next_url)
    return books, next_url


# ── Public: detail page ───────────────────────────────────────────────────────

def parse_detail_page(html: str, url: str) -> dict:
    """
    Parse a book detail page and return a rich record.

    Fields returned
    ---------------
    title, url, price_gbp, price_excl_tax_gbp, price_incl_tax_gbp,
    tax_gbp, rating, in_stock, stock_quantity, upc, category,
    num_reviews, description, image_url
    """
    soup = _soup(html)
    record: dict = {"url": url}

    # ── Title ──────────────────────────────────────────────────────────────
    h1 = soup.select_one("article.product_page h1")
    record["title"] = _clean(h1.get_text()) if h1 else ""

    # ── Price (primary) ────────────────────────────────────────────────────
    price_tag = soup.select_one("p.price_color")
    record["price_gbp"] = _parse_price(price_tag.get_text()) if price_tag else None

    # ── Star rating ────────────────────────────────────────────────────────
    rating_tag = soup.select_one("p.star-rating")
    record["rating"] = _parse_rating(rating_tag)

    # ── Availability ───────────────────────────────────────────────────────
    avail_tag = soup.select_one("p.instock.availability")
    if avail_tag:
        in_stock, qty = _parse_stock(avail_tag.get_text())
        record["in_stock"] = in_stock
        record["stock_quantity"] = qty
    else:
        record["in_stock"] = False
        record["stock_quantity"] = None

    # ── Description ────────────────────────────────────────────────────────
    desc_header = soup.find("div", id="product_description")
    if desc_header:
        desc_p = desc_header.find_next_sibling("p")
        record["description"] = _clean(desc_p.get_text()) if desc_p else ""
    else:
        record["description"] = ""

    # ── Product table (UPC, prices, tax, reviews) ──────────────────────────
    table = soup.select_one("table.table-striped")
    table_data: dict[str, str] = {}
    if table:
        for row in table.select("tr"):
            th = row.select_one("th")
            td = row.select_one("td")
            if th and td:
                table_data[_clean(th.get_text())] = _clean(td.get_text())

    record["upc"] = table_data.get("UPC", "")
    record["price_excl_tax_gbp"] = _parse_price(
        table_data.get("Price (excl. tax)", "")
    )
    record["price_incl_tax_gbp"] = _parse_price(
        table_data.get("Price (incl. tax)", "")
    )
    record["tax_gbp"] = _parse_price(table_data.get("Tax", ""))
    record["num_reviews"] = int(table_data.get("Number of reviews", "0") or "0")

    # ── Category (breadcrumb) ──────────────────────────────────────────────
    breadcrumbs = soup.select("ul.breadcrumb li a")
    # breadcrumb order: Home > Books > <Category> (last anchor before active)
    record["category"] = (
        _clean(breadcrumbs[-1].get_text()) if len(breadcrumbs) >= 2 else ""
    )

    # ── Image URL ──────────────────────────────────────────────────────────
    img_tag = soup.select_one("#product_gallery img")
    img_src = img_tag.get("src", "") if img_tag else ""
    from urllib.parse import urljoin as _urljoin
    record["image_url"] = _urljoin(url, img_src)

    logger.debug("Parsed detail page: %s", record.get("title"))
    return record
