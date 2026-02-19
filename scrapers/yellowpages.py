"""
Yellow Pages scraper.

Scrapes https://www.yellowpages.com for businesses in MCA-friendly industries
across configured cities.  Collects business name, phone, address, website,
and category — the minimum data set needed to qualify and contact a lead.

Rate-limiting: polite sleep between every request (see BaseScraper._polite_sleep).
"""
import logging
from bs4 import BeautifulSoup
from tqdm import tqdm

import config
from .base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.yellowpages.com/search"


class YellowPagesScraper(BaseScraper):
    source_name = "yellowpages"

    def scrape(self) -> list[dict]:
        total_target = config.MAX_LEADS_PER_SOURCE
        categories = config.MCA_TARGET_CATEGORIES
        locations = config.TARGET_LOCATIONS

        with tqdm(
            total=total_target,
            desc="YellowPages",
            unit="lead",
            colour="yellow",
        ) as pbar:
            for location in locations:
                if len(self.leads) >= total_target:
                    break
                for category in categories:
                    if len(self.leads) >= total_target:
                        break
                    self._scrape_category(category, location, pbar, total_target)

        logger.info(
            "[YellowPages] Collected %d leads across %d categories / %d cities",
            len(self.leads),
            len(categories),
            len(locations),
        )
        return self.leads

    # ── private ───────────────────────────────────────────────────────────────

    def _scrape_category(
        self,
        category: str,
        location: dict,
        pbar: tqdm,
        total_target: int,
        max_pages: int = 5,
    ):
        city = location["city"]
        state = location["state"]
        geo = f"{city}, {state}"

        for page in range(1, max_pages + 1):
            if len(self.leads) >= total_target:
                return

            params = {"search_terms": category, "geo_location_terms": geo, "page": page}

            try:
                resp = self._get(BASE_URL, params=params)
            except Exception as exc:
                logger.warning("[YellowPages] Request failed (%s %s p%d): %s", category, geo, page, exc)
                return

            soup = BeautifulSoup(resp.text, "lxml")
            listings = soup.select("div.result")

            if not listings:
                break  # no more pages

            for listing in listings:
                if len(self.leads) >= total_target:
                    return
                lead = self._parse_listing(listing, category, city, state)
                if lead:
                    self.leads.append(lead)
                    pbar.update(1)

    def _parse_listing(
        self, listing, category: str, city: str, state: str
    ) -> dict | None:
        try:
            name_el = listing.select_one("a.business-name span")
            name = self._clean(name_el.text if name_el else None)
            if not name:
                return None

            phone_el = listing.select_one("div.phones.phone.primary")
            phone = self._clean(phone_el.text if phone_el else None)

            street_el = listing.select_one("span.street-address")
            locality_el = listing.select_one("span.locality")
            address = self._clean(
                (street_el.text if street_el else "")
                + " "
                + (locality_el.text if locality_el else "")
            )

            website_el = listing.select_one("a.track-visit-website")
            website = website_el["href"] if website_el and website_el.get("href") else ""

            cats_els = listing.select("div.categories a")
            cats = ", ".join(el.text.strip() for el in cats_els) if cats_els else category

            return {
                "source": self.source_name,
                "business_name": name,
                "phone": phone,
                "address": address,
                "city": city,
                "state": state,
                "website": website,
                "category": cats,
                "email": "",
                "review_count": 0,
                "rating": 0.0,
                "mca_intent": False,
                "intent_notes": "",
            }
        except Exception as exc:
            logger.debug("[YellowPages] Parse error: %s", exc)
            return None
