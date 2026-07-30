"""
fetcher.py
==========
Responsible for a single concern: given a URL, return its HTML text.

Features
--------
- Sets the honest bot User-Agent on every request
- Asks the PolitenessGuard for permission before each fetch (robots.txt)
- Sleeps between requests via PolitenessGuard.wait()
- Retries transient failures with exponential back-off
- Raises clear exceptions on hard failures
"""

import logging
import time
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .politeness import PolitenessGuard, USER_AGENT, RobotsPolicyError

logger = logging.getLogger(__name__)

# ── Retry strategy ────────────────────────────────────────────────────────────
_RETRY_STRATEGY = Retry(
    total=3,
    backoff_factor=1.0,            # sleeps: 1s, 2s, 4s
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"],
    raise_on_status=False,
)

_TIMEOUT = (5, 15)  # (connect, read) seconds


def _build_session() -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=_RETRY_STRATEGY)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


class FetchError(Exception):
    """Raised when a URL cannot be fetched after all retries."""


class Fetcher:
    """
    Polite HTTP fetcher.

    Parameters
    ----------
    guard : PolitenessGuard
        Shared guard instance to enforce robots.txt and rate limits.
    """

    def __init__(self, guard: Optional[PolitenessGuard] = None):
        self.guard = guard or PolitenessGuard()
        self._session = _build_session()

    def fetch(self, url: str) -> str:
        """
        Fetch *url* and return its decoded HTML text.

        Steps
        -----
        1. Check robots.txt permission (raises RobotsPolicyError if blocked).
        2. Sleep for the configured inter-request delay.
        3. Issue GET request; retry on transient errors.
        4. Raise FetchError on non-200 or network failure.

        Returns
        -------
        str
            UTF-8 decoded response body.
        """
        # Step 1 – robots.txt
        self.guard.check_allowed(url)

        # Step 2 – rate limit
        self.guard.wait()

        # Step 3 – HTTP GET
        logger.info("GET %s", url)
        try:
            response = self._session.get(url, timeout=_TIMEOUT)
        except requests.RequestException as exc:
            raise FetchError(f"Network error fetching {url}: {exc}") from exc

        # Step 4 – status check
        if response.status_code != 200:
            raise FetchError(
                f"HTTP {response.status_code} for {url}"
            )

        response.encoding = response.apparent_encoding or "utf-8"
        logger.debug("Fetched %d bytes from %s", len(response.text), url)
        return response.text

    def close(self) -> None:
        """Release the underlying connection pool."""
        self._session.close()

    # ── Context manager ───────────────────────────────────────────────────────

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *_) -> None:
        self.close()
