# 🤖 The Polite Scraper

> *A production-quality web scraper that collects book data from [books.toscrape.com](http://books.toscrape.com) — built with the professionalism layer most tutorials skip.*

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## What & Why

A huge share of "AI applications" are really **data-gathering applications with a model attached** — and nobody teaches the gathering part well.

This project is that missing workshop. It implements the full scraping pipeline:

```
Fetch → Parse → Extract → Clean → Structure → Store
```

…with the professionalism layer baked in from the start:

| Concern | Implementation |
|---|---|
| **robots.txt** | Auto-fetched and obeyed via `urllib.robotparser` |
| **Rate limiting** | Configurable delay between every request (default 1.5 s) |
| **Bot identification** | Honest `User-Agent` header names this project + GitHub URL |
| **Retries** | Exponential back-off on 429/5xx with `urllib3` Retry |
| **Clean data** | Typed, validated, normalised records — not raw HTML soup |
| **Dual output** | JSONL (for RAG pipelines) + CSV (for human inspection) |

The scraped output is designed to feed directly into Week 6's RAG corpus. Build it well here and W6 gets much easier.

---

## Project Structure

```
the-polite-scraper/
│
├── scraper/                   # Core library
│   ├── __init__.py
│   ├── politeness.py          # robots.txt + rate limiting
│   ├── fetcher.py             # HTTP GET with retry & User-Agent
│   ├── parser.py              # HTML → raw dict (listing + detail pages)
│   ├── cleaner.py             # Raw dict → validated, typed, clean record
│   └── storage.py             # Writes JSONL and CSV output files
│
├── tests/
│   ├── test_parser.py         # Unit tests — no network required
│   └── test_cleaner.py        # Unit tests — no network required
│
├── main.py                    # CLI entry point + pipeline orchestrator
├── requirements.txt
├── pytest.ini
├── .gitignore
└── README.md
```

---

## Quick Start

### 1. Clone & install

```bash
git clone https://github.com/iamshresthraj/the-polite-scraper.git
cd the-polite-scraper

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Run the scraper

```bash
# Scrape 20 books (fast demo)
python main.py --max-books 20

# Scrape only the Mystery category
python main.py --category mystery

# Listing-page data only (no detail fetches — much faster)
python main.py --max-books 100 --no-detail

# Full crawl (all ~1000 books, ~25 min at default 1.5 s delay)
python main.py

# Custom output directory and verbose logging
python main.py --max-books 50 --output-dir ./data --log-level DEBUG
```

### 3. Run the tests

```bash
pytest
```

---

## CLI Reference

```
usage: polite-scraper [-h] [--max-books N] [--category SLUG]
                      [--delay SECONDS] [--output-dir DIR]
                      [--run-name NAME] [--no-detail]
                      [--log-level {DEBUG,INFO,WARNING,ERROR}]

Options:
  --max-books N, -n N     Stop after N books (default: unlimited)
  --category SLUG, -c     Scrape one category only (e.g. mystery, travel)
  --delay SECONDS, -d     Seconds between requests (default: 1.5)
  --output-dir DIR, -o    Output directory (default: ./output)
  --run-name NAME         Label for output filenames (default: UTC timestamp)
  --no-detail             Listing data only — skips detail page fetches
  --log-level LEVEL       DEBUG | INFO | WARNING | ERROR (default: INFO)
```

---

## Output Schema

Every scraped record contains the following fields, written to both **JSONL** and **CSV**:

| Field | Type | Description |
|---|---|---|
| `title` | `str` | Full book title |
| `url` | `str` | Canonical detail page URL |
| `category` | `str` | Genre / category (e.g. Mystery, Travel) |
| `rating` | `int` | Star rating 1–5 |
| `price_gbp` | `float` | Displayed price (GBP) |
| `price_excl_tax_gbp` | `float` | Price excluding tax |
| `price_incl_tax_gbp` | `float` | Price including tax |
| `tax_gbp` | `float` | Tax amount |
| `in_stock` | `bool` | Availability flag |
| `stock_quantity` | `int\|null` | Units available (if shown) |
| `upc` | `str` | Universal Product Code |
| `num_reviews` | `int` | Review count |
| `description` | `str` | Full product description (cleaned) |
| `image_url` | `str` | Absolute cover image URL |
| `scraped_at` | `str` | ISO-8601 UTC timestamp of when the record was collected |

### Example JSONL record

```json
{
  "title": "Sharp Objects",
  "url": "http://books.toscrape.com/catalogue/sharp-objects_1/index.html",
  "category": "Mystery",
  "rating": 4,
  "price_gbp": 47.82,
  "price_excl_tax_gbp": 47.82,
  "price_incl_tax_gbp": 47.82,
  "tax_gbp": 0.0,
  "in_stock": true,
  "stock_quantity": 20,
  "upc": "e00eb4fd7b871a48",
  "num_reviews": 0,
  "description": "A chilling debut from Gillian Flynn.",
  "image_url": "http://books.toscrape.com/media/cache/ab/cd/cover.jpg",
  "scraped_at": "2026-07-30T15:30:00.000000+00:00"
}
```

---

## Architecture Deep-Dive

### The Pipeline

```
main.py (orchestrator)
    │
    ├─▶ PolitenessGuard        [politeness.py]
    │     • Reads robots.txt once per domain (cached)
    │     • Tracks last-fetch time; sleeps as needed
    │
    ├─▶ Fetcher                [fetcher.py]
    │     • Sets User-Agent on every request
    │     • Asks PolitenessGuard before each fetch
    │     • Retries on 429/5xx (exponential back-off)
    │
    ├─▶ Parser                 [parser.py]
    │     • parse_listing_page() → stubs + next_url
    │     • parse_detail_page()  → rich raw dict
    │
    ├─▶ Cleaner                [cleaner.py]
    │     • Type coercion (str → float, int, bool)
    │     • Validates rating range [1-5]
    │     • Strips "...more" suffixes from descriptions
    │     • Fills missing excl-tax price from main price
    │
    └─▶ Storage                [storage.py]
          • Stamps scraped_at timestamp (UTC)
          • Appends to .jsonl  (streaming, resume-safe)
          • Writes row to .csv (human-readable)
```

### Why JSONL?

JSON Lines (`.jsonl`) is the ideal format for RAG corpora:

- **Streamable** — load one record at a time without reading the whole file into memory
- **Appendable** — if the scraper is interrupted, records already written are safe
- **Directly ingestible** — most vector DB loaders (LangChain, LlamaIndex, Chroma) accept JSONL out of the box

### The Politeness Contract

This scraper treats the target site as a guest, not a target:

1. **Identification** — the User-Agent string clearly names the bot, links to this repo, and describes its purpose.
2. **robots.txt** — fetched once per domain, cached for the session. If the URL is disallowed, a `RobotsPolicyError` is raised and the URL is skipped.
3. **Rate limiting** — a configurable delay (default 1.5 s) is enforced between *every* HTTP request. Even between listing pages.
4. **Retry hygiene** — the scraper backs off exponentially and never hammers the server on 429 (Too Many Requests).

---

## Running All Tests

Tests are fully offline — no network calls required.

```bash
pytest -v
```

Expected output:

```
tests/test_cleaner.py::TestCleanRecord::test_all_schema_fields_present PASSED
tests/test_cleaner.py::TestCleanRecord::test_bool_coercion_in_stock PASSED
tests/test_cleaner.py::TestCleanRecord::test_bool_coercion_out_of_stock PASSED
...
tests/test_parser.py::TestParseDetail::test_category PASSED
tests/test_parser.py::TestParseListing::test_full_title_extracted PASSED
...
========================= 25 passed in 0.45s =========================
```

---

## Design Decisions & Trade-offs

| Decision | Rationale |
|---|---|
| `requests` + `BeautifulSoup` | Simple, readable, no JS rendering needed (site is static HTML) |
| `lxml` parser | Faster and more lenient than `html.parser`; handles quirky HTML well |
| JSONL + CSV dual output | JSONL for machine consumption; CSV for quick human spot-checks |
| Detail page per book | Listing pages lack UPC, description, and full stock info |
| `--no-detail` flag | Fast preview mode — 50 books in ~5 s vs. ~2 min with details |
| Configurable delay | Site owners vary; 1.5 s is a polite default, adjust as needed |

---

## Target Site

[books.toscrape.com](http://books.toscrape.com) — a purpose-built sandbox for practising web scraping.  
From their homepage: *"We love being scraped!"*

> **Note**: Prices and ratings on the site are randomly generated and have no real-world meaning. Perfect for pipeline practice.

---

## License

MIT — see [LICENSE](LICENSE).
