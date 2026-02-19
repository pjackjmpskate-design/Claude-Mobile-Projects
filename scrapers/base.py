"""
Base scraper with shared session management, rate-limiting, and retry logic.
"""
import time
import random
import logging
import requests
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

import config

logger = logging.getLogger(__name__)

_DESKTOP_UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
]


class BaseScraper:
    """
    Shared base for all scrapers.

    Provides:
    - Requests session with randomised User-Agent headers
    - Polite delay between requests (config.REQUEST_DELAY ± jitter)
    - Automatic retry on transient HTTP errors
    """

    source_name: str = "base"

    def __init__(self):
        self.session = requests.Session()
        self._set_random_ua()
        self.session.proxies.update(config.PROXIES)
        self.leads: list[dict] = []

    # ── internal helpers ──────────────────────────────────────────────────────

    def _set_random_ua(self):
        ua = random.choice(_DESKTOP_UAS)
        self.session.headers.update(
            {
                "User-Agent": ua,
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
        )

    def _polite_sleep(self):
        jitter = random.uniform(0.5, 1.5)
        time.sleep(config.REQUEST_DELAY * jitter)

    @retry(
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout)),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=16),
        reraise=True,
    )
    def _get(self, url: str, **kwargs) -> requests.Response:
        self._polite_sleep()
        resp = self.session.get(url, timeout=15, **kwargs)
        resp.raise_for_status()
        return resp

    # ── public interface ──────────────────────────────────────────────────────

    def scrape(self) -> list[dict]:
        """Override in subclass.  Returns a list of raw lead dicts."""
        raise NotImplementedError

    @staticmethod
    def _clean(value: str | None) -> str:
        if not value:
            return ""
        return " ".join(value.split()).strip()
