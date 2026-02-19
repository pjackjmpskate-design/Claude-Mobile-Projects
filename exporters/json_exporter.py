"""
JSON exporter — full lead data with run metadata.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import config

logger = logging.getLogger(__name__)


class JsonExporter:
    def export(self, leads: list[dict], run_id: str) -> str:
        out_dir = Path(config.OUTPUT_DIR) / run_id
        out_dir.mkdir(parents=True, exist_ok=True)

        payload = {
            "run_id": run_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_leads": len(leads),
            "tier_breakdown": {
                "A": sum(1 for l in leads if l.get("tier") == "A"),
                "B": sum(1 for l in leads if l.get("tier") == "B"),
                "C": sum(1 for l in leads if l.get("tier") == "C"),
            },
            "leads": leads,
        }

        out_path = out_dir / "leads.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)

        logger.info("[JSON] Wrote %d leads → %s", len(leads), out_path)
        return str(out_path)
