"""
politeness.py
=============
Enforces polite scraping behaviour:
  - Reads and respects robots.txt (urllib.robotparser)
  - Maintains a per-domain delay between requests
  - Adds an honest User-Agent that identifies the bot
"""

import time
import logging
from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# ── Bot identification ────────────────────────────────────────────────────────
USER_AGENT = (
    "PoliteScraperBot/1.0 "
    "(educational project; https://github.com/iamshresthraj/the-polite-scraper)"
)

# ── Default delay between requests (seconds) ─────────────────────────────────
DEFAULT_DELAY: float = 1.5


class RobotsPolicyError(Exception):
    """Raised when a URL is disallowed by robots.txt."""


class PolitenessGuard:
    """
    Centralises all polite-scraping concerns.

    Usage
    -----
    guard = PolitenessGuard(delay=1.5)
    guard.check_allowed(url)   # raises RobotsPolicyError if disallowed
    guard.wait()               # sleeps for the configured delay
    """

    def __init__(self, delay: float = DEFAULT_DELAY):
        self.delay = delay
        self._parsers: dict[str, RobotFileParser] = {}
        self._last_fetch_time: float = 0.0

    # ── robots.txt helpers ────────────────────────────────────────────────────

    def _base_url(self, url: str) -> str:
        p = urlparse(url)
        return f"{p.scheme}://{p.netloc}"

    def _get_parser(self, url: str) -> RobotFileParser:
        base = self._base_url(url)
        if base not in self._parsers:
            robots_url = f"{base}/robots.txt"
            parser = RobotFileParser()
            parser.set_url(robots_url)
            try:
                parser.read()
                logger.info("robots.txt fetched from %s", robots_url)
            except Exception as exc:
                # If robots.txt is unreachable, be conservative and allow
                logger.warning(
                    "Could not fetch robots.txt from %s (%s). "
                    "Proceeding cautiously.",
                    robots_url, exc,
                )
            self._parsers[base] = parser
        return self._parsers[base]

    def check_allowed(self, url: str) -> None:
        """
        Check whether *url* is allowed for our User-Agent.

        Raises
        ------
        RobotsPolicyError
            If robots.txt explicitly disallows the URL.
        """
        parser = self._get_parser(url)
        if not parser.can_fetch(USER_AGENT, url):
            raise RobotsPolicyError(
                f"robots.txt disallows fetching: {url}"
            )
        logger.debug("robots.txt allows: %s", url)

    # ── Rate limiting ─────────────────────────────────────────────────────────

    def wait(self) -> None:
        """
        Sleep long enough to honour the configured inter-request delay.
        On the very first call no sleep occurs (no previous request yet).
        """
        elapsed = time.monotonic() - self._last_fetch_time
        remaining = self.delay - elapsed
        if remaining > 0:
            logger.debug("Rate-limit sleep: %.2fs", remaining)
            time.sleep(remaining)
        self._last_fetch_time = time.monotonic()
