"""
tests/test_cleaner.py
=====================
Unit tests for the scraper.cleaner module.
"""

import pytest
from scraper.cleaner import clean_record, SCHEMA_FIELDS


def _base_raw(**overrides) -> dict:
    """Return a minimal valid raw record (as returned by parse_detail_page)."""
    base = {
        "title": "My Book",
        "url": "http://books.toscrape.com/catalogue/my-book_1/index.html",
        "category": "Fiction",
        "rating": 4,
        "price_gbp": 19.99,
        "price_excl_tax_gbp": 19.99,
        "price_incl_tax_gbp": 19.99,
        "tax_gbp": 0.0,
        "in_stock": True,
        "stock_quantity": 10,
        "upc": "abc123",
        "num_reviews": 2,
        "description": "A great book. ...more",
        "image_url": "http://books.toscrape.com/media/cache/ab/cd/cover.jpg",
    }
    base.update(overrides)
    return base


class TestCleanRecord:

    def test_all_schema_fields_present(self):
        clean = clean_record(_base_raw())
        for field in SCHEMA_FIELDS:
            assert field in clean, f"Missing field: {field}"

    def test_price_preserved(self):
        clean = clean_record(_base_raw())
        assert clean["price_gbp"] == pytest.approx(19.99)

    def test_description_more_suffix_removed(self):
        clean = clean_record(_base_raw(description="Great read. ...more"))
        assert "...more" not in clean["description"]
        assert clean["description"] == "Great read."

    def test_rating_out_of_range_becomes_none(self):
        clean = clean_record(_base_raw(rating=6))
        assert clean["rating"] is None

    def test_invalid_rating_becomes_none(self):
        clean = clean_record(_base_raw(rating=0))
        assert clean["rating"] is None

    def test_none_price_stays_none(self):
        clean = clean_record(_base_raw(price_gbp=None, price_excl_tax_gbp=None))
        assert clean["price_gbp"] is None

    def test_fallback_price_excl_tax(self):
        """When price_excl_tax_gbp is missing, fall back to price_gbp."""
        clean = clean_record(_base_raw(price_excl_tax_gbp=None, price_gbp=9.99))
        assert clean["price_excl_tax_gbp"] == pytest.approx(9.99)

    def test_empty_title_is_allowed(self):
        """Empty title should not raise; just be an empty string."""
        clean = clean_record(_base_raw(title=""))
        assert clean["title"] == ""

    def test_scraped_at_is_none_before_save(self):
        clean = clean_record(_base_raw())
        assert clean["scraped_at"] is None

    def test_string_coercion_for_upc(self):
        clean = clean_record(_base_raw(upc=12345))
        assert isinstance(clean["upc"], str)

    def test_bool_coercion_in_stock(self):
        clean = clean_record(_base_raw(in_stock="In stock"))
        assert clean["in_stock"] is True

    def test_bool_coercion_out_of_stock(self):
        clean = clean_record(_base_raw(in_stock="Out of stock"))
        assert clean["in_stock"] is False

    def test_stock_quantity_none_when_not_available(self):
        clean = clean_record(_base_raw(stock_quantity=None))
        assert clean["stock_quantity"] is None

    def test_num_reviews_default_zero(self):
        clean = clean_record(_base_raw(num_reviews=None))
        assert clean["num_reviews"] == 0
