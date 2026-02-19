"""
Yelp scraper.

Strategy A (preferred): Yelp Fusion REST API — returns structured JSON with
review counts, ratings, phone numbers, and categories.  Requires a free API
key set in YELP_API_KEY env var.

Strategy B (fallback): HTML scraping of public Yelp search results.

MCA fundability note: Yelp review count is a strong proxy for a business being
active and generating revenue — both prerequisites for MCA approval.
"""
import logging
from bs4 import BeautifulSoup
from tqdm import tqdm

import config
from .base import BaseScraper

logger = logging.getLogger(__name__)

YELP_API_SEARCH = "https://api.yelp.com/v3/businesses/search"
YELP_SEARCH_URL = "https://www.yelp.com/search"


class YelpScraper(BaseScraper):
    source_name = "yelp"

    def scrape(self) -> list[dict]:
        total_target = config.MAX_LEADS_PER_SOURCE
        use_api = bool(config.YELP_API_KEY)

        if use_api:
            logger.info("[Yelp] Using Fusion API")
            scrape_fn = self._scrape_via_api
        else:
            logger.info("[Yelp] No API key — using HTML scraping")
            scrape_fn = self._scrape_via_html

        with tqdm(
            total=total_target,
            desc="Yelp     ",
            unit="lead",
            colour="red",
        ) as pbar:
            for location in config.TARGET_LOCATIONS:
                if len(self.leads) >= total_target:
                    break
                for category in config.MCA_TARGET_CATEGORIES:
                    if len(self.leads) >= total_target:
                        break
                    scrape_fn(category, location, pbar, total_target)

        logger.info("[Yelp] Collected %d leads", len(self.leads))
        return self.leads

    # ── Fusion API path ───────────────────────────────────────────────────────

    def _scrape_via_api(self, category, location, pbar, total_target):
        city, state = location["city"], location["state"]
        headers = {"Authorization": f"Bearer {config.YELP_API_KEY}"}
        offset = 0
        limit = 50

        while len(self.leads) < total_target:
            params = {
                "term": category,
                "location": f"{city}, {state}",
                "limit": limit,
                "offset": offset,
            }
            try:
                resp = self._get(YELP_API_SEARCH, params=params, headers=headers)
            except Exception as exc:
                logger.warning("[Yelp API] %s", exc)
                break

            data = resp.json()
            businesses = data.get("businesses", [])
            if not businesses:
                break

            for biz in businesses:
                if len(self.leads) >= total_target:
                    return
                lead = self._parse_api_business(biz, city, state, category)
                if lead:
                    self.leads.append(lead)
                    pbar.update(1)

            if offset + limit >= data.get("total", 0):
                break
            offset += limit

    def _parse_api_business(self, biz: dict, city: str, state: str, category: str) -> dict | None:
        try:
            loc = biz.get("location", {})
            cats = ", ".join(c["title"] for c in biz.get("categories", []))
            return {
                "source": self.source_name,
                "business_name": self._clean(biz.get("name")),
                "phone": self._clean(biz.get("display_phone", "")),
                "address": self._clean(
                    " ".join(
                        filter(None, [loc.get("address1"), loc.get("address2")])
                    )
                ),
                "city": self._clean(loc.get("city", city)),
                "state": self._clean(loc.get("state", state)),
                "website": biz.get("url", ""),
                "category": cats or category,
                "email": "",
                "review_count": biz.get("review_count", 0),
                "rating": float(biz.get("rating", 0)),
                "mca_intent": False,
                "intent_notes": "",
            }
        except Exception as exc:
            logger.debug("[Yelp API] Parse error: %s", exc)
            return None

    # ── HTML scraping fallback ────────────────────────────────────────────────

    def _scrape_via_html(self, category, location, pbar, total_target, max_pages=3):
        city, state = location["city"], location["state"]
        geo = f"{city}, {state}"

        for start in range(0, max_pages * 10, 10):
            if len(self.leads) >= total_target:
                return

            params = {"find_desc": category, "find_loc": geo, "start": start}
            try:
                resp = self._get(YELP_SEARCH_URL, params=params)
            except Exception as exc:
                logger.warning("[Yelp HTML] %s", exc)
                return

            soup = BeautifulSoup(resp.text, "lxml")

            # Yelp's class names are generated; we target stable data attributes
            cards = soup.select('[data-testid="serp-ia-card"]') or soup.select("li.regular-search-result")

            if not cards:
                # Try alternative selector pattern
                cards = soup.find_all("div", attrs={"data-testid": True})

            if not cards:
                logger.debug("[Yelp HTML] No cards found for %s in %s", category, geo)
                break

            for card in cards:
                if len(self.leads) >= total_target:
                    return
                lead = self._parse_html_card(card, category, city, state)
                if lead:
                    self.leads.append(lead)
                    pbar.update(1)

    def _parse_html_card(self, card, category, city, state) -> dict | None:
        try:
            name_el = card.select_one("a.css-19v1rkv") or card.select_one('[class*="businessName"]')
            if not name_el:
                name_el = card.find("a", href=lambda h: h and "/biz/" in str(h))
            name = self._clean(name_el.text if name_el else "")
            if not name:
                return None

            phone_el = card.select_one("p.css-1p9ibgf") or card.find("p", string=lambda t: t and "(" in str(t))
            phone = self._clean(phone_el.text if phone_el else "")

            rating_el = card.find("div", attrs={"aria-label": True})
            rating_text = rating_el["aria-label"] if rating_el else ""
            rating = 0.0
            if rating_text:
                for part in rating_text.split():
                    try:
                        rating = float(part)
                        break
                    except ValueError:
                        continue

            return {
                "source": self.source_name,
                "business_name": name,
                "phone": phone,
                "address": "",
                "city": city,
                "state": state,
                "website": "",
                "category": category,
                "email": "",
                "review_count": 0,
                "rating": rating,
                "mca_intent": False,
                "intent_notes": "",
            }
        except Exception as exc:
            logger.debug("[Yelp HTML] Parse error: %s", exc)
            return None
