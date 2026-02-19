"""
Reddit funding-intent scraper.

Mines subreddits like r/smallbusiness and r/entrepreneur for posts where
business owners explicitly ask about funding, cash advances, or working capital.

These are the HIGHEST INTENT leads in the pipeline — the business owner has
self-identified their need for capital in a public post.

Two modes:
  1. PRAW (Reddit API) — preferred; requires API credentials.
  2. JSON endpoint fallback — uses Reddit's public .json API, no credentials needed.
"""
import logging
import re
from datetime import datetime, timezone
from tqdm import tqdm

import config
from .base import BaseScraper

logger = logging.getLogger(__name__)

# Regex that flags a post as expressing MCA / funding interest
_INTENT_RE = re.compile(
    "|".join(re.escape(kw) for kw in config.FUNDING_KEYWORDS),
    re.IGNORECASE,
)

# Regex to loosely extract a phone number from post text
_PHONE_RE = re.compile(r"\b(\(?\d{3}\)?[\s\-.]?\d{3}[\s\-.]?\d{4})\b")

# Common high-value business types mentioned in posts
_BIZ_TYPE_RE = re.compile(
    r"\b(restaurant|bar|salon|shop|store|clinic|gym|trucking|contractor|"
    r"bakery|cafe|laundry|daycare|auto|dental|medical|retail|plumber|"
    r"electrician|roofer|landscap\w+|hotel|motel)\b",
    re.IGNORECASE,
)


class RedditFundingScraper(BaseScraper):
    source_name = "reddit"

    def scrape(self) -> list[dict]:
        use_praw = bool(config.REDDIT_CLIENT_ID and config.REDDIT_CLIENT_SECRET)

        total_target = config.MAX_LEADS_PER_SOURCE

        with tqdm(
            total=total_target,
            desc="Reddit   ",
            unit="lead",
            colour="cyan",
        ) as pbar:
            if use_praw:
                logger.info("[Reddit] Using PRAW (authenticated)")
                self._scrape_praw(pbar, total_target)
            else:
                logger.info("[Reddit] Using public JSON endpoint (no credentials)")
                self._scrape_json(pbar, total_target)

        logger.info("[Reddit] Collected %d high-intent leads", len(self.leads))
        return self.leads

    # ── PRAW path ─────────────────────────────────────────────────────────────

    def _scrape_praw(self, pbar, total_target):
        try:
            import praw  # type: ignore
        except ImportError:
            logger.warning("[Reddit] praw not installed; falling back to JSON")
            self._scrape_json(pbar, total_target)
            return

        reddit = praw.Reddit(
            client_id=config.REDDIT_CLIENT_ID,
            client_secret=config.REDDIT_CLIENT_SECRET,
            user_agent=config.REDDIT_USER_AGENT,
        )

        for sub_name in config.FUNDING_SUBREDDITS:
            if len(self.leads) >= total_target:
                break
            try:
                subreddit = reddit.subreddit(sub_name)
                for sort in ("new", "hot", "top"):
                    if len(self.leads) >= total_target:
                        break
                    posts = getattr(subreddit, sort)(limit=100)
                    for post in posts:
                        if len(self.leads) >= total_target:
                            break
                        lead = self._post_to_lead(
                            title=post.title,
                            body=getattr(post, "selftext", ""),
                            url=f"https://reddit.com{post.permalink}",
                            author=str(post.author) if post.author else "",
                            created_utc=post.created_utc,
                            subreddit=sub_name,
                        )
                        if lead:
                            self.leads.append(lead)
                            pbar.update(1)
            except Exception as exc:
                logger.warning("[Reddit PRAW] r/%s: %s", sub_name, exc)

    # ── Public JSON fallback ──────────────────────────────────────────────────

    def _scrape_json(self, pbar, total_target):
        for keyword in config.FUNDING_KEYWORDS:
            if len(self.leads) >= total_target:
                break
            for sub in config.FUNDING_SUBREDDITS:
                if len(self.leads) >= total_target:
                    break
                url = f"https://www.reddit.com/r/{sub}/search.json"
                params = {
                    "q": keyword,
                    "restrict_sr": 1,
                    "sort": "new",
                    "limit": 100,
                    "t": "year",
                }
                try:
                    resp = self._get(url, params=params)
                    data = resp.json()
                    children = data.get("data", {}).get("children", [])
                    for item in children:
                        if len(self.leads) >= total_target:
                            break
                        p = item.get("data", {})
                        lead = self._post_to_lead(
                            title=p.get("title", ""),
                            body=p.get("selftext", ""),
                            url=f"https://reddit.com{p.get('permalink', '')}",
                            author=p.get("author", ""),
                            created_utc=p.get("created_utc", 0),
                            subreddit=sub,
                        )
                        if lead:
                            self.leads.append(lead)
                            pbar.update(1)
                except Exception as exc:
                    logger.warning("[Reddit JSON] r/%s '%s': %s", sub, keyword, exc)

    # ── Shared parsing ────────────────────────────────────────────────────────

    def _post_to_lead(
        self,
        title: str,
        body: str,
        url: str,
        author: str,
        created_utc: float,
        subreddit: str,
    ) -> dict | None:
        full_text = f"{title} {body}"

        intent_match = _INTENT_RE.search(full_text)
        if not intent_match:
            return None  # not a funding-intent post

        matched_keyword = intent_match.group(0)

        # Extract any phone number left in the post
        phone_match = _PHONE_RE.search(body)
        phone = phone_match.group(1) if phone_match else ""

        # Guess business type from text
        biz_match = _BIZ_TYPE_RE.search(full_text)
        category = biz_match.group(1).capitalize() if biz_match else "Small Business"

        posted_at = (
            datetime.fromtimestamp(created_utc, tz=timezone.utc).strftime("%Y-%m-%d")
            if created_utc
            else ""
        )

        return {
            "source": self.source_name,
            "business_name": f"Reddit: u/{author}",
            "phone": phone,
            "address": "",
            "city": "",
            "state": "",
            "website": url,
            "category": category,
            "email": "",
            "review_count": 0,
            "rating": 0.0,
            "mca_intent": True,
            "intent_notes": f'Keyword: "{matched_keyword}" | r/{subreddit} | {posted_at} | {title[:120]}',
        }
