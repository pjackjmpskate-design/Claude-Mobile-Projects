# MCA Lead Scraper

Scrapes publicly available business data and forum posts to surface businesses that are:

1. **Fundable** — active, have reviews, have contact info, in MCA-friendly industries
2. **Interested** — explicitly asking about business funding, cash advances, or working capital

## Architecture

```
main.py                   ← Orchestrator / CLI
├── scrapers/
│   ├── yellowpages.py    ← Business directories (name, phone, address, category)
│   ├── yelp.py           ← Yelp (review count & rating as revenue proxy)
│   └── reddit.py         ← High-intent posts from r/smallbusiness, r/entrepreneur, etc.
├── processors/
│   ├── lead_scorer.py    ← Fundability + intent scoring → Tier A/B/C
│   └── deduplicator.py   ← Dedup by phone number / name+city
└── exporters/
    ├── csv_exporter.py   ← CRM-ready CSVs (one per tier)
    └── json_exporter.py  ← Full JSON with run metadata
```

## Lead Scoring

| Signal | Points |
|--------|--------|
| Has phone number | 15 |
| Has address | 10 |
| Has website | 10 |
| Has email | 10 |
| 51+ reviews (active revenue) | 15 |
| 11-50 reviews | 10 |
| 1-10 reviews | 5 |
| Rating ≥ 4.0 | 10 |
| High-value MCA industry | 10 |
| Explicit funding intent keyword | 20+ |

**Tiers:**
- **A (≥ 75)** — Hot lead, call first
- **B (50-74)** — Warm lead
- **C (40-49)** — Cold but qualified

## Quick Start

```bash
# 1. Clone and install
pip install -r requirements.txt

# 2. Copy and configure environment
cp .env.example .env
# Edit .env — add Reddit API creds, target cities, etc.

# 3. Run (all sources)
python main.py

# 4. Run specific sources
python main.py --sources reddit yellowpages

# 5. Increase lead volume
python main.py --max 1000

# 6. Lower the score threshold to get more leads
python main.py --min-score 30
```

## Output

Each run creates `leads/<timestamp>/`:

```
leads/20260219_143022/
├── all_leads.csv        ← All qualified leads (CRM import)
├── tier_A_leads.csv     ← Hot leads (highest composite score)
├── tier_B_leads.csv     ← Warm leads
├── tier_C_leads.csv     ← Cold but qualified
└── leads.json           ← Full data + run metadata
```

CSV columns: `tier, composite_score, fundability_score, intent_score, business_name, phone, email, address, city, state, website, category, review_count, rating, mca_intent, intent_notes, source`

## Configuration

All settings are in `.env` (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `TARGET_LOCATIONS` | 6 major cities | Semicolon-separated `City,ST` pairs |
| `MAX_LEADS_PER_SOURCE` | 500 | Cap per scraper |
| `REQUEST_DELAY_SECONDS` | 2 | Polite delay between requests |
| `REDDIT_CLIENT_ID` | — | Reddit API app ID |
| `REDDIT_CLIENT_SECRET` | — | Reddit API secret |
| `YELP_API_KEY` | — | Yelp Fusion API key (free tier: 500 calls/day) |
| `HTTP_PROXY` / `HTTPS_PROXY` | — | Optional proxy for high-volume runs |

## Getting API Keys

**Reddit (free, recommended):**
1. Go to https://www.reddit.com/prefs/apps
2. Create a "script" app
3. Copy client_id and secret to `.env`

**Yelp Fusion (free tier: 500 req/day):**
1. Go to https://fusion.yelp.com
2. Create an app → copy API key to `.env`

## Target Industries

The scraper targets 30+ MCA-friendly categories including:
- Food & Beverage (restaurants, bars, food trucks, cafes)
- Retail (clothing, electronics, furniture, auto parts)
- Services (auto repair, salons, dry cleaners)
- Medical (dentists, chiropractors, urgent care)
- Trades (contractors, plumbers, electricians, roofers)
- Transportation (trucking, towing, auto dealers)
- Other (gyms, daycare, hotels)

## Legal & Ethical Notes

- Only scrapes **publicly available** business information
- Respects rate limits with configurable delays
- Does not bypass any authentication or paywalls
- Complies with applicable data scraping norms for public business data
- Reddit posts scraped are **publicly visible** posts by business owners self-identifying their funding needs
