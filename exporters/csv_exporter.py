"""
CSV exporter.

Writes one CSV per tier (A, B, C) plus an all_leads master file.
Column order is optimised for a dialer / CRM import.
"""
import csv
import logging
import os
from datetime import datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

COLUMNS = [
    "tier",
    "composite_score",
    "fundability_score",
    "intent_score",
    "business_name",
    "phone",
    "email",
    "address",
    "city",
    "state",
    "website",
    "category",
    "review_count",
    "rating",
    "mca_intent",
    "intent_notes",
    "source",
]


class CsvExporter:
    def export(self, leads: list[dict], run_id: str) -> list[str]:
        out_dir = Path(config.OUTPUT_DIR) / run_id
        out_dir.mkdir(parents=True, exist_ok=True)

        files_written: list[str] = []

        # Master file
        master_path = out_dir / "all_leads.csv"
        self._write_csv(master_path, leads)
        files_written.append(str(master_path))

        # Per-tier files
        for tier in ("A", "B", "C"):
            tier_leads = [l for l in leads if l.get("tier") == tier]
            if tier_leads:
                tier_path = out_dir / f"tier_{tier}_leads.csv"
                self._write_csv(tier_path, tier_leads)
                files_written.append(str(tier_path))
                logger.info(
                    "[CSV] Tier %s: %d leads → %s", tier, len(tier_leads), tier_path
                )

        return files_written

    def _write_csv(self, path: Path, leads: list[dict]):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(leads)
        logger.info("[CSV] Wrote %d rows → %s", len(leads), path)
