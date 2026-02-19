"""
Central configuration for the MCA Lead Scraper.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Output ────────────────────────────────────────────────────────────────────
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "leads")
MAX_LEADS_PER_SOURCE = int(os.getenv("MAX_LEADS_PER_SOURCE", 500))
REQUEST_DELAY = float(os.getenv("REQUEST_DELAY_SECONDS", 2.0))

# ── Reddit credentials ────────────────────────────────────────────────────────
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "MCALeadScraper/1.0")

# ── Yelp ─────────────────────────────────────────────────────────────────────
YELP_API_KEY = os.getenv("YELP_API_KEY", "")

# ── Proxies ───────────────────────────────────────────────────────────────────
PROXIES = {}
if os.getenv("HTTP_PROXY"):
    PROXIES["http"] = os.getenv("HTTP_PROXY")
if os.getenv("HTTPS_PROXY"):
    PROXIES["https"] = os.getenv("HTTPS_PROXY")

# ── Target locations ──────────────────────────────────────────────────────────
_raw_locations = os.getenv(
    "TARGET_LOCATIONS",
    "New York,NY;Los Angeles,CA;Chicago,IL;Houston,TX;Phoenix,AZ;Miami,FL",
)
TARGET_LOCATIONS = []
for pair in _raw_locations.split(";"):
    parts = [p.strip() for p in pair.split(",")]
    if len(parts) == 2:
        TARGET_LOCATIONS.append({"city": parts[0], "state": parts[1]})

# ── MCA target industries ─────────────────────────────────────────────────────
# These industries have historically high MCA conversion rates:
# high card-processing volume, seasonal cash flow, or need for fast capital.
MCA_TARGET_CATEGORIES = [
    # Food & Beverage
    "restaurants",
    "bars",
    "food trucks",
    "catering",
    "bakeries",
    "coffee shops",
    # Retail
    "retail stores",
    "clothing stores",
    "electronics stores",
    "furniture stores",
    "auto parts",
    # Services
    "auto repair",
    "body shops",
    "salons",
    "spas",
    "dry cleaners",
    "laundromats",
    # Medical / Dental
    "dentists",
    "chiropractors",
    "optometrists",
    "urgent care",
    "veterinarians",
    # Trades / Construction
    "contractors",
    "plumbers",
    "electricians",
    "roofers",
    "landscaping",
    # Transportation
    "trucking",
    "towing",
    "auto dealers",
    # Other
    "gyms",
    "daycare",
    "hotels",
    "motels",
]

# ── Reddit subreddits to mine for funding intent ──────────────────────────────
FUNDING_SUBREDDITS = [
    "smallbusiness",
    "entrepreneur",
    "business",
    "startups",
    "Entrepreneur",
    "ecommerce",
    "Flipping",
]

FUNDING_KEYWORDS = [
    "merchant cash advance",
    "mca funding",
    "business loan",
    "working capital",
    "need funding",
    "need capital",
    "cash flow problem",
    "business financing",
    "alternative lending",
    "fast business loan",
    "bad credit business loan",
    "looking for investors",
    "business line of credit",
    "invoice factoring",
    "short term loan",
    "small business funding",
]

# ── Fundability scoring weights ───────────────────────────────────────────────
SCORE_WEIGHTS = {
    "has_phone": 15,
    "has_email": 10,
    "has_website": 10,
    "has_address": 10,
    "review_count_1_10": 5,
    "review_count_11_50": 10,
    "review_count_51_plus": 15,
    "rating_3_plus": 5,
    "rating_4_plus": 10,
    "been_in_business_flag": 15,
    "mca_intent_keyword": 20,
    "high_value_industry": 10,
}

MIN_FUNDABLE_SCORE = 40  # leads below this are filtered out
