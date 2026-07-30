"""
main.py
=======
Orchestrates the full scraping pipeline for books.toscrape.com.

Pipeline
--------
  Fetcher → parse listing → paginate → fetch each detail page
          → parse detail → clean → save (JSONL + CSV)

Usage (CLI)
-----------
  python main.py                        # scrape all 1000 books (slow but complete)
  python main.py --max-books 50         # stop after 50 books
  python main.py --category mystery     # only scrape the Mystery category
  python main.py --delay 2.0            # 2-second pause between requests
  python main.py --output-dir ./data    # custom output directory
  python main.py --no-detail            # listing data only (fast preview)
  python main.py --log-level DEBUG      # verbose logging

See python main.py --help for full option list.
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

from scraper.politeness import PolitenessGuard
from scraper.fetcher import Fetcher, FetchError
from scraper.parser import parse_listing_page, parse_detail_page
from scraper.cleaner import clean_record
from scraper.storage import Storage

# ── Defaults ──────────────────────────────────────────────────────────────────
BASE_URL = "http://books.toscrape.com/"
CATALOGUE_BASE = "http://books.toscrape.com/catalogue/"
DEFAULT_DELAY = 1.5
DEFAULT_OUTPUT = Path("output")


# ── Logging setup ─────────────────────────────────────────────────────────────

def _configure_logging(level: str) -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        level=numeric,
        stream=sys.stdout,
    )


# ── Category URL helper ───────────────────────────────────────────────────────

def _category_url(category: Optional[str]) -> str:
    """Return the first-page URL for a given category slug, or the root."""
    if not category:
        return BASE_URL
    slug = category.lower().replace(" ", "-")
    # The site uses numeric suffixes; try common ones first
    # Full category list: books.toscrape.com/catalogue/category/books/
    return (
        f"http://books.toscrape.com/catalogue/category/books/{slug}_1/index.html"
    )


# ── Main pipeline ─────────────────────────────────────────────────────────────

def run(
    start_url: str,
    max_books: Optional[int],
    fetch_detail: bool,
    fetcher: Fetcher,
    storage: Storage,
) -> int:
    """
    Crawl listing pages starting from *start_url*, fetch each book's detail
    page, clean the record, and save it.

    Returns the total number of books saved.
    """
    log = logging.getLogger(__name__)
    saved = 0
    page_url: Optional[str] = start_url

    while page_url:
        # ── Fetch & parse listing page ────────────────────────────────────
        try:
            listing_html = fetcher.fetch(page_url)
        except FetchError as exc:
            log.error("Failed to fetch listing page %s: %s", page_url, exc)
            break

        stubs, next_page_url = parse_listing_page(listing_html, page_url)
        log.info("Listing page %s → %d book stubs", page_url, len(stubs))

        for stub in stubs:
            if max_books is not None and saved >= max_books:
                log.info("Reached max-books limit (%d). Stopping.", max_books)
                return saved

            if fetch_detail:
                # ── Fetch & parse detail page ─────────────────────────────
                try:
                    detail_html = fetcher.fetch(stub["detail_url"])
                    raw = parse_detail_page(detail_html, stub["detail_url"])
                except FetchError as exc:
                    log.warning(
                        "Skipping '%s' – detail fetch failed: %s",
                        stub["title"], exc,
                    )
                    continue
            else:
                # Listing-only mode: use what we already have
                raw = {
                    "title": stub["title"],
                    "url": stub["detail_url"],
                    "price_gbp": stub["price_gbp"],
                    "rating": stub["rating"],
                    "in_stock": stub["in_stock"],
                    "image_url": stub["image_url"],
                    # Fields not available from listing:
                    "category": "",
                    "price_excl_tax_gbp": stub["price_gbp"],
                    "price_incl_tax_gbp": None,
                    "tax_gbp": None,
                    "upc": "",
                    "num_reviews": 0,
                    "description": "",
                    "stock_quantity": None,
                }

            clean = clean_record(raw)
            storage.save(clean)
            saved += 1
            log.info(
                "[%d] Saved: %s (GBP %.2f, rating: %s/5)",
                saved,
                clean["title"][:50],
                clean["price_gbp"] or 0,
                clean["rating"] or "?",
            )

        page_url = next_page_url

    return saved


# ── CLI ───────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="polite-scraper",
        description=(
            "A polite, robots.txt-respecting scraper for books.toscrape.com.\n"
            "Outputs structured JSONL and CSV files ready for RAG ingestion."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--max-books", "-n",
        type=int,
        default=None,
        metavar="N",
        help="Stop after collecting N books (default: no limit = all ~1000).",
    )
    p.add_argument(
        "--category", "-c",
        type=str,
        default=None,
        metavar="SLUG",
        help=(
            "Scrape only a specific category by its URL slug "
            "(e.g. mystery, science, travel).  Default: all books."
        ),
    )
    p.add_argument(
        "--delay", "-d",
        type=float,
        default=DEFAULT_DELAY,
        metavar="SECONDS",
        help=f"Minimum seconds between requests (default: {DEFAULT_DELAY}).",
    )
    p.add_argument(
        "--output-dir", "-o",
        type=Path,
        default=DEFAULT_OUTPUT,
        metavar="DIR",
        help=f"Directory for output files (default: {DEFAULT_OUTPUT}).",
    )
    p.add_argument(
        "--run-name",
        type=str,
        default=None,
        metavar="NAME",
        help="Label embedded in output filenames (default: UTC timestamp).",
    )
    p.add_argument(
        "--no-detail",
        action="store_true",
        default=False,
        help=(
            "Skip detail-page fetches; save listing-level data only. "
            "Much faster but missing UPC, description, and tax fields."
        ),
    )
    p.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging verbosity (default: INFO).",
    )
    return p


def main() -> None:
    args = _build_parser().parse_args()
    _configure_logging(args.log_level)
    log = logging.getLogger(__name__)

    start_url = _category_url(args.category)
    log.info("═══════════════════════════════════════════════════════")
    log.info(" The Polite Scraper — books.toscrape.com")
    log.info("  Start URL : %s", start_url)
    log.info("  Max books : %s", args.max_books or "unlimited")
    log.info("  Delay     : %.1fs between requests", args.delay)
    log.info("  Detail    : %s", "no (listing only)" if args.no_detail else "yes")
    log.info("  Output    : %s", args.output_dir)
    log.info("═══════════════════════════════════════════════════════")

    guard = PolitenessGuard(delay=args.delay)

    with Fetcher(guard=guard) as fetcher:
        with Storage(output_dir=args.output_dir, run_name=args.run_name) as storage:
            total = run(
                start_url=start_url,
                max_books=args.max_books,
                fetch_detail=not args.no_detail,
                fetcher=fetcher,
                storage=storage,
            )

    log.info("Done. %d book(s) saved.", total)
    log.info("  JSONL -> %s", storage.jsonl_path)
    log.info("  CSV   -> %s", storage.csv_path)


if __name__ == "__main__":
    main()
