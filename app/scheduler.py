"""
APScheduler integration for LeadFlow Pro.
Runs the MCA scraper every Monday at 8 AM and delivers leads to active subscribers.
"""
import csv
import logging
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

_scheduler = None


def run_scraper_and_deliver():
    """Run the scraper, save the batch, and email every active subscriber."""
    from . import database as db
    from .mailer import send_leads_email

    logger.info("=" * 55)
    logger.info("Weekly lead job starting…")

    # ── 1. Run the scraper ────────────────────────────────────────────────
    result = subprocess.run(
        [sys.executable, "main.py", "--max", "500"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logger.error("Scraper exited with error:\n%s", result.stderr[-2000:])
        return

    # ── 2. Find latest run directory ──────────────────────────────────────
    leads_dir = Path("leads")
    if not leads_dir.exists():
        logger.error("No leads/ directory found after scraper run.")
        return

    run_dirs = sorted([d for d in leads_dir.iterdir() if d.is_dir()], reverse=True)
    if not run_dirs:
        logger.error("No run directories inside leads/")
        return

    latest    = run_dirs[0]
    run_id    = latest.name
    tier_a, tier_b, tier_c = 0, 0, 0

    for csv_file in latest.glob("tier_*.csv"):
        try:
            with open(csv_file, newline="", encoding="utf-8") as f:
                count = sum(1 for _ in csv.reader(f)) - 1  # exclude header
            count = max(count, 0)
            if "_A_" in csv_file.name:
                tier_a = count
            elif "_B_" in csv_file.name:
                tier_b = count
            elif "_C_" in csv_file.name:
                tier_c = count
        except Exception:
            pass

    logger.info("Scraper done — A:%d  B:%d  C:%d", tier_a, tier_b, tier_c)

    # ── 3. Save batch record ──────────────────────────────────────────────
    batch = db.save_batch(run_id, tier_a, tier_b, tier_c, str(latest))

    # ── 4. Deliver to each active subscriber ──────────────────────────────
    subscribers = db.get_all_active_subscribers()
    delivered   = 0

    for sub in subscribers:
        plan = sub["plan"]
        # Starter gets Tier A only; Pro / Agency get all leads
        csv_path = str(
            latest / ("tier_A_leads.csv" if plan == "starter" else "all_leads.csv")
        )
        try:
            send_leads_email(
                to_email=sub["email"],
                plan=plan,
                csv_path=csv_path,
                run_id=run_id,
                tier_a=tier_a,
                tier_b=tier_b,
                tier_c=tier_c,
            )
            if batch:
                db.record_delivery(sub["id"], batch["id"])
            delivered += 1
            logger.info("  Delivered → %s (%s)", sub["email"], plan)
        except Exception as exc:
            logger.error("  Failed → %s: %s", sub["email"], exc)

    logger.info("Delivered to %d / %d subscribers", delivered, len(subscribers))
    logger.info("=" * 55)


def start_scheduler():
    """Start the background scheduler. Call once at server startup."""
    global _scheduler
    from apscheduler.schedulers.background import BackgroundScheduler

    _scheduler = BackgroundScheduler(timezone="America/New_York")
    _scheduler.add_job(
        run_scraper_and_deliver,
        trigger="cron",
        day_of_week="mon",
        hour=8,
        minute=0,
        id="weekly_leads",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Scheduler started — leads run every Monday @ 8 AM ET")
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
