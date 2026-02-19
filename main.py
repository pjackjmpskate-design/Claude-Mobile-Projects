#!/usr/bin/env python3
"""
MCA Lead Scraper — main entry point.

Usage:
    python main.py [--sources yellowpages yelp reddit] [--max N]

Scrapes public business data and forum posts to surface businesses that are:
  1. Likely fundable (active, revenue-generating, contactable)
  2. Showing explicit or implicit interest in merchant cash advance / business funding

Output:
    leads/<run_id>/all_leads.csv
    leads/<run_id>/tier_A_leads.csv  (hot leads — call first)
    leads/<run_id>/tier_B_leads.csv
    leads/<run_id>/tier_C_leads.csv
    leads/<run_id>/leads.json
"""
import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import colorlog

import config
from scrapers import YellowPagesScraper, YelpScraper, RedditFundingScraper
from processors import LeadScorer, Deduplicator
from exporters import CsvExporter, JsonExporter


# ── Logging setup ─────────────────────────────────────────────────────────────

def _setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    handler = colorlog.StreamHandler()
    handler.setFormatter(
        colorlog.ColoredFormatter(
            "%(log_color)s%(asctime)s [%(levelname)s]%(reset)s %(message)s",
            datefmt="%H:%M:%S",
            log_colors={
                "DEBUG": "cyan",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "bold_red",
            },
        )
    )
    log_dir = Path(config.OUTPUT_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_dir / "scraper.log")
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)
    root.addHandler(file_handler)


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parse_args():
    parser = argparse.ArgumentParser(
        description="Scrape publicly available data for MCA-fundable business leads."
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=["yellowpages", "yelp", "reddit", "all"],
        default=["all"],
        help="Which sources to scrape (default: all)",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=config.MAX_LEADS_PER_SOURCE,
        help=f"Max leads per source (default: {config.MAX_LEADS_PER_SOURCE})",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=config.MIN_FUNDABLE_SCORE,
        help=f"Minimum composite score to keep a lead (default: {config.MIN_FUNDABLE_SCORE})",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    args = _parse_args()
    _setup_logging(args.verbose)

    # Override config with CLI flags
    config.MAX_LEADS_PER_SOURCE = args.max
    config.MIN_FUNDABLE_SCORE = args.min_score

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    logger = logging.getLogger(__name__)
    logger.info("=" * 60)
    logger.info("MCA Lead Scraper — run %s", run_id)
    logger.info("Max leads per source : %d", config.MAX_LEADS_PER_SOURCE)
    logger.info("Min fundable score   : %d", config.MIN_FUNDABLE_SCORE)
    logger.info("Target locations     : %d cities", len(config.TARGET_LOCATIONS))
    logger.info("=" * 60)

    sources = args.sources
    if "all" in sources:
        sources = ["yellowpages", "yelp", "reddit"]

    # ── 1. Scrape ─────────────────────────────────────────────────────────────
    raw_leads: list[dict] = []

    scraper_map = {
        "yellowpages": YellowPagesScraper,
        "yelp": YelpScraper,
        "reddit": RedditFundingScraper,
    }

    for source_name in sources:
        logger.info("▶ Scraping source: %s", source_name)
        scraper = scraper_map[source_name]()
        try:
            leads = scraper.scrape()
            raw_leads.extend(leads)
            logger.info("✓ %s returned %d raw leads", source_name, len(leads))
        except Exception as exc:
            logger.error("✗ %s failed: %s", source_name, exc, exc_info=args.verbose)

    logger.info("Total raw leads collected: %d", len(raw_leads))

    if not raw_leads:
        logger.warning("No leads collected. Check your network / config and try again.")
        sys.exit(0)

    # ── 2. Deduplicate ────────────────────────────────────────────────────────
    dedup = Deduplicator()
    unique_leads = dedup.process(raw_leads)

    # ── 3. Score & filter ─────────────────────────────────────────────────────
    scorer = LeadScorer()
    qualified_leads = scorer.process(unique_leads)

    logger.info(
        "Qualified leads after scoring (>= %d): %d",
        config.MIN_FUNDABLE_SCORE,
        len(qualified_leads),
    )

    if not qualified_leads:
        logger.warning("No leads passed the fundability filter. Lower --min-score and retry.")
        sys.exit(0)

    # ── 4. Export ─────────────────────────────────────────────────────────────
    csv_exp = CsvExporter()
    csv_files = csv_exp.export(qualified_leads, run_id)

    json_exp = JsonExporter()
    json_file = json_exp.export(qualified_leads, run_id)

    # ── 5. Summary ────────────────────────────────────────────────────────────
    tiers = {"A": 0, "B": 0, "C": 0}
    for l in qualified_leads:
        tiers[l.get("tier", "C")] += 1

    logger.info("=" * 60)
    logger.info("RUN COMPLETE — %s", run_id)
    logger.info("  Tier A (hot)  : %d leads", tiers["A"])
    logger.info("  Tier B (warm) : %d leads", tiers["B"])
    logger.info("  Tier C (cold) : %d leads", tiers["C"])
    logger.info("  Total         : %d leads", len(qualified_leads))
    logger.info("Output directory: leads/%s/", run_id)
    for f in csv_files:
        logger.info("  CSV  → %s", f)
    logger.info("  JSON → %s", json_file)
    logger.info("=" * 60)

    # Print top 5 Tier-A leads to console for quick preview
    tier_a = [l for l in qualified_leads if l.get("tier") == "A"]
    if tier_a:
        print("\n--- TOP TIER-A LEADS (preview) ---")
        for i, lead in enumerate(tier_a[:5], 1):
            print(
                f"{i}. [{lead['composite_score']:>3}] {lead['business_name']} | "
                f"{lead['phone'] or 'no phone'} | {lead['city']}, {lead['state']} | "
                f"{lead['category']}"
            )
        print(f"\nFull results saved to: leads/{run_id}/\n")


if __name__ == "__main__":
    main()
