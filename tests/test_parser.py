"""
tests/test_parser.py
====================
Unit tests for the scraper.parser module.
Exercises both listing-page and detail-page parsing with real HTML
fixtures (no network required).
"""

import pytest
from scraper.parser import (
    parse_listing_page,
    parse_detail_page,
    _parse_price,
    _parse_stock,
    _parse_rating,
)

# ── Fixtures ──────────────────────────────────────────────────────────────────

LISTING_HTML = """
<html>
<body>
<ol class="row">
  <li>
    <article class="product_pod">
      <div class="image_container">
        <img src="../media/cache/xx/yy/cover.jpg" alt="Test Book" />
      </div>
      <p class="star-rating Three"></p>
      <h3><a href="../catalogue/test-book_1/index.html" title="Test Book: A Full Title">Test Book</a></h3>
      <div class="product_price">
        <p class="price_color">£12.34</p>
        <p class="instock availability">In stock</p>
      </div>
    </article>
  </li>
</ol>
<ul class="pager">
  <li class="next"><a href="page-2.html">next</a></li>
</ul>
</body>
</html>
"""

DETAIL_HTML = """
<html>
<body>
<ul class="breadcrumb">
  <li><a href="../../index.html">Home</a></li>
  <li><a href="../category/books_1/index.html">Books</a></li>
  <li><a href="../category/books/mystery_3/index.html">Mystery</a></li>
  <li class="active">Sharp Objects</li>
</ul>
<article class="product_page">
  <div id="product_gallery" class="carousel">
    <img src="../../media/cache/ab/cd/cover.jpg" alt="Sharp Objects"/>
  </div>
  <div class="col-sm-6 product_main">
    <h1>Sharp Objects</h1>
    <p class="price_color">£47.82</p>
    <p class="instock availability">
      <i class="icon-ok"></i>
      In stock (20 available)
    </p>
    <p class="star-rating Four"></p>
  </div>
  <div id="product_description"><h2>Product Description</h2></div>
  <p>A chilling debut novel. ...more</p>
  <table class="table table-striped">
    <tr><th>UPC</th><td>abcdef123456</td></tr>
    <tr><th>Product Type</th><td>Books</td></tr>
    <tr><th>Price (excl. tax)</th><td>£47.82</td></tr>
    <tr><th>Price (incl. tax)</th><td>£47.82</td></tr>
    <tr><th>Tax</th><td>£0.00</td></tr>
    <tr><th>Availability</th><td>In stock (20 available)</td></tr>
    <tr><th>Number of reviews</th><td>0</td></tr>
  </table>
</article>
</body>
</html>
"""


# ── Utility function tests ────────────────────────────────────────────────────

class TestParsePrice:
    def test_normal(self):
        assert _parse_price("£51.77") == pytest.approx(51.77)

    def test_no_symbol(self):
        assert _parse_price("9.99") == pytest.approx(9.99)

    def test_zero(self):
        assert _parse_price("£0.00") == pytest.approx(0.0)

    def test_empty(self):
        assert _parse_price("") is None

    def test_garbage(self):
        assert _parse_price("N/A") is None


class TestParseStock:
    def test_in_stock_with_qty(self):
        in_stock, qty = _parse_stock("In stock (22 available)")
        assert in_stock is True
        assert qty == 22

    def test_in_stock_no_qty(self):
        in_stock, qty = _parse_stock("In stock")
        assert in_stock is True
        assert qty is None

    def test_out_of_stock(self):
        in_stock, qty = _parse_stock("Out of stock")
        assert in_stock is False
        assert qty is None


class TestParseRating:
    def test_three_stars(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<p class="star-rating Three"></p>', "lxml")
        tag = soup.find("p")
        assert _parse_rating(tag) == 3

    def test_none_tag(self):
        assert _parse_rating(None) is None

    def test_unknown_class(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<p class="star-rating Unknown"></p>', "lxml")
        tag = soup.find("p")
        assert _parse_rating(tag) is None


# ── Listing page tests ────────────────────────────────────────────────────────

class TestParseListing:
    def setup_method(self):
        self.base = "http://books.toscrape.com/catalogue/category/books_1/"
        self.books, self.next_url = parse_listing_page(LISTING_HTML, self.base)

    def test_one_book_found(self):
        assert len(self.books) == 1

    def test_full_title_extracted(self):
        assert self.books[0]["title"] == "Test Book: A Full Title"

    def test_price_parsed(self):
        assert self.books[0]["price_gbp"] == pytest.approx(12.34)

    def test_rating_parsed(self):
        assert self.books[0]["rating"] == 3

    def test_in_stock(self):
        assert self.books[0]["in_stock"] is True

    def test_detail_url_absolute(self):
        url = self.books[0]["detail_url"]
        assert url.startswith("http")

    def test_next_url_present(self):
        assert self.next_url is not None
        assert "page-2" in self.next_url


# ── Detail page tests ─────────────────────────────────────────────────────────

class TestParseDetail:
    def setup_method(self):
        self.record = parse_detail_page(
            DETAIL_HTML,
            "http://books.toscrape.com/catalogue/sharp-objects_1/index.html",
        )

    def test_title(self):
        assert self.record["title"] == "Sharp Objects"

    def test_price(self):
        assert self.record["price_gbp"] == pytest.approx(47.82)

    def test_rating(self):
        assert self.record["rating"] == 4

    def test_in_stock(self):
        assert self.record["in_stock"] is True

    def test_stock_quantity(self):
        assert self.record["stock_quantity"] == 20

    def test_upc(self):
        assert self.record["upc"] == "abcdef123456"

    def test_category(self):
        assert self.record["category"] == "Mystery"

    def test_description_no_more_suffix(self):
        # "...more" should be stripped by clean_record, not parser
        assert "...more" in self.record["description"]  # parser leaves it

    def test_num_reviews(self):
        assert self.record["num_reviews"] == 0

    def test_tax(self):
        assert self.record["tax_gbp"] == pytest.approx(0.0)
