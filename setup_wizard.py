#!/usr/bin/env python3
"""
LeadFlow Pro — One-Command Setup Wizard
========================================
Run this exactly once:

    python setup_wizard.py

It will:
  1. Check your Python version
  2. Install all required packages
  3. Walk you through configuration (Stripe, email, admin login)
  4. Create Stripe subscription products automatically
  5. Initialize the database
  6. Launch your live web service

After setup, your landing page is live at http://localhost:5000
Leads are auto-delivered every Monday at 8 AM.
"""

import getpass
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path


# ── Colours ───────────────────────────────────────────────────────────────────

def _c(code, text): return f"\033[{code}m{text}\033[0m"
RED    = lambda t: _c("31", t)
GREEN  = lambda t: _c("32", t)
YELLOW = lambda t: _c("33", t)
BLUE   = lambda t: _c("34", t)
BOLD   = lambda t: _c("1",  t)
DIM    = lambda t: _c("2",  t)


# ── Helpers ───────────────────────────────────────────────────────────────────

def ask(prompt, default="", secret=False):
    """Prompt the user; return their input or the default."""
    shown_default = f" [{DIM(default)}]" if default else ""
    full_prompt   = f"  {BLUE('›')} {prompt}{shown_default}: "
    try:
        if secret:
            val = getpass.getpass(full_prompt)
        else:
            val = input(full_prompt).strip()
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(0)
    return val or default


def section(title):
    print(f"\n{BOLD(BLUE('═' * 55))}")
    print(f"  {BOLD(title)}")
    print(f"{BOLD(BLUE('═' * 55))}")


def ok(msg):   print(f"  {GREEN('✓')} {msg}")
def warn(msg): print(f"  {YELLOW('⚠')} {msg}")
def err(msg):  print(f"  {RED('✗')} {msg}")
def info(msg): print(f"  {DIM('·')} {msg}")


# ── Steps ─────────────────────────────────────────────────────────────────────

def check_python():
    section("Step 1 · Python Version")
    major, minor = sys.version_info[:2]
    if (major, minor) < (3, 8):
        err(f"Python {major}.{minor} detected — Python 3.8+ required.")
        err("Please upgrade: https://python.org/downloads")
        sys.exit(1)
    ok(f"Python {major}.{minor} — good to go.")


def install_deps():
    section("Step 2 · Installing Dependencies")
    req_file = Path("requirements_app.txt")
    if not req_file.exists():
        err("requirements_app.txt not found. Make sure you're running this from the project folder.")
        sys.exit(1)
    info("Installing packages (this takes ~30 seconds the first time)…")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-r", str(req_file)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        err("pip install failed:")
        print(result.stderr[-1000:])
        sys.exit(1)
    ok("All packages installed.")


def collect_config():
    section("Step 3 · Stripe Payment Setup")
    print(f"""
  {BOLD("Get your Stripe API keys:")}
  {DIM('1. Go to:')} https://dashboard.stripe.com/apikeys
  {DIM('2. Copy your Secret Key (sk_live_... or sk_test_...)')}
  {DIM('3. Copy your Publishable Key (pk_live_... or pk_test_...)')}
  {DIM('4. For webhooks, go to: Developers → Webhooks → Add endpoint')}
  {DIM('   URL: http://YOUR_DOMAIN/webhook/stripe')}
  {DIM('   Events: checkout.session.completed, customer.subscription.*')}
    """)

    stripe_secret = ask("Stripe Secret Key (sk_...)")
    stripe_pub    = ask("Stripe Publishable Key (pk_...)")
    webhook_sec   = ask("Stripe Webhook Secret (whsec_...) — press Enter to configure later")

    section("Step 4 · Email Setup (for delivering leads)")
    print(f"""
  {BOLD("Using Gmail?")}
  {DIM('1. Go to:')} https://myaccount.google.com/apppasswords
  {DIM('2. Create an App Password for "Mail"')}
  {DIM('3. Use that 16-character password below (not your regular password)')}

  {BOLD("Using another provider?")} Enter its SMTP host/port below.
    """)

    smtp_host  = ask("SMTP Host", "smtp.gmail.com")
    smtp_port  = ask("SMTP Port", "587")
    smtp_user  = ask("Your email address")
    smtp_pass  = ask("Email password / app password", secret=True)
    from_name  = ask("Display name for emails", "LeadFlow Pro")

    section("Step 5 · Admin Account")
    print(f"  {DIM('This account lets you log into /admin to see subscribers and revenue.')}\n")
    admin_email = ask("Admin email address")
    admin_pass  = ask("Admin password", secret=True)
    admin_pass2 = ask("Confirm admin password", secret=True)
    while admin_pass != admin_pass2:
        warn("Passwords don't match. Try again.")
        admin_pass  = ask("Admin password", secret=True)
        admin_pass2 = ask("Confirm admin password", secret=True)

    section("Step 6 · Business Config")
    biz_name = ask("Your service name", "LeadFlow Pro")
    site_url  = ask("Your public URL (e.g. https://yourdomain.com)", "http://localhost:5000")

    return {
        "STRIPE_SECRET_KEY":      stripe_secret,
        "STRIPE_PUBLISHABLE_KEY": stripe_pub,
        "STRIPE_WEBHOOK_SECRET":  webhook_sec,
        "SMTP_HOST":              smtp_host,
        "SMTP_PORT":              smtp_port,
        "SMTP_USER":              smtp_user,
        "SMTP_PASS":              smtp_pass,
        "FROM_EMAIL":             smtp_user,
        "FROM_NAME":              from_name,
        "ADMIN_EMAIL":            admin_email,
        "ADMIN_PASSWORD":         admin_pass,
        "BUSINESS_NAME":          biz_name,
        "SITE_URL":               site_url.rstrip("/"),
        "SECRET_KEY":             secrets.token_hex(32),
    }


def write_env(cfg: dict):
    lines = []
    for k, v in cfg.items():
        escaped = str(v).replace('"', '\\"')
        lines.append(f'{k}="{escaped}"')
    Path(".env").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok(".env file written.")


def setup_stripe_products(cfg: dict) -> dict:
    section("Step 7 · Creating Stripe Subscription Products")

    sk = cfg.get("STRIPE_SECRET_KEY", "")
    if not sk.startswith("sk_"):
        warn("No valid Stripe key — skipping product creation.")
        warn("You can create products manually at stripe.com and add the Price IDs to .env")
        return {}

    try:
        import stripe as _stripe
        _stripe.api_key = sk
    except ImportError:
        warn("stripe package not importable yet — skipping.")
        return {}

    plans = [
        ("STARTER", "LeadFlow Pro — Starter (50 Leads/Week)", 9700),
        ("PRO",     "LeadFlow Pro — Pro (200 Leads/Week)",    19700),
        ("AGENCY",  "LeadFlow Pro — Agency (500 Leads/Week)", 39700),
    ]
    price_ids = {}
    for key, name, amount in plans:
        try:
            product = _stripe.Product.create(name=name)
            price   = _stripe.Price.create(
                product=product.id,
                unit_amount=amount,
                currency="usd",
                recurring={"interval": "month"},
            )
            price_ids[key] = price.id
            ok(f"{name}  →  {price.id}")
        except Exception as exc:
            warn(f"Could not create '{name}': {exc}")

    return price_ids


def save_price_ids(price_ids: dict):
    if not price_ids:
        return
    with open(".env", "a", encoding="utf-8") as f:
        for key, pid in price_ids.items():
            f.write(f'STRIPE_PRICE_{key}="{pid}"\n')
    ok("Stripe Price IDs saved to .env")


def init_database():
    section("Step 8 · Initializing Database")
    # Reload env so app modules pick up the freshly written .env
    _load_dotenv_now()
    from app.database import init_db
    init_db()
    ok("SQLite database created at data/leadflow.db")


def create_admin(cfg: dict):
    from app.database import create_admin as _create
    _create(cfg["ADMIN_EMAIL"], cfg["ADMIN_PASSWORD"])
    ok(f"Admin account created: {cfg['ADMIN_EMAIL']}")


def _load_dotenv_now():
    """Read .env into os.environ without importing dotenv at module level."""
    env_path = Path(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        key  = key.strip()
        val  = raw.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


def launch_server(cfg: dict):
    section("Ready! Starting LeadFlow Pro")
    site_url = cfg.get("SITE_URL", "http://localhost:5000")
    admin_email = cfg.get("ADMIN_EMAIL", "")

    print(f"""
  {GREEN(BOLD('Your LeadFlow Pro service is now live!'))}

  {BOLD('Landing page:')}  {site_url}
  {BOLD('Admin panel:')}   {site_url}/admin
  {BOLD('Admin login:')}   {admin_email}

  {DIM('Leads are auto-scraped & delivered every Monday at 8 AM.')}
  {DIM('Use the Admin panel to manually trigger a scrape or check subscribers.')}

  {YELLOW(BOLD('To make your service publicly accessible:'))}
  {DIM('  Option A (ngrok, free):')}
  {DIM('    pip install ngrok')}
  {DIM('    ngrok http 5000')}
  {DIM('    Update SITE_URL in .env with the ngrok https URL')}

  {DIM('  Option B (VPS, $5/mo):')}
  {DIM('    Deploy to DigitalOcean / Hetzner and run:')}
  {DIM('    python setup_wizard.py')}
  {DIM('    (same command, works on any Linux server)')}

  {BOLD('Press Ctrl+C to stop the server.')}
    """)

    # Start the scheduler
    from app.scheduler import start_scheduler
    start_scheduler()

    # Start the web server
    from app.web import create_app
    app = create_app()

    try:
        from waitress import serve
        serve(app, host="0.0.0.0", port=5000, threads=4)
    except ImportError:
        # Fallback to Flask dev server
        app.run(host="0.0.0.0", port=5000, debug=False)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"""
{BOLD(BLUE('╔══════════════════════════════════════════════════════╗'))}
{BOLD(BLUE('║'))}      {BOLD('LeadFlow Pro — Setup Wizard')}                   {BOLD(BLUE('║'))}
{BOLD(BLUE('║'))}      {DIM('Fresh MCA leads delivered weekly on autopilot')}  {BOLD(BLUE('║'))}
{BOLD(BLUE('╚══════════════════════════════════════════════════════╝'))}

  This wizard will set up your complete lead subscription service.
  It only needs to run {BOLD('once')}. After that, everything is automated.
    """)

    # Check for existing .env — offer to skip config
    if Path(".env").exists():
        skip = ask("Existing .env found. Skip config and just start the server? (y/n)", "n")
        if skip.lower().startswith("y"):
            _load_dotenv_now()
            from app.database import init_db
            init_db()
            cfg = {k: os.environ.get(k, "") for k in [
                "ADMIN_EMAIL", "ADMIN_PASSWORD", "BUSINESS_NAME", "SITE_URL"
            ]}
            launch_server(cfg)
            return

    check_python()
    install_deps()
    cfg = collect_config()
    write_env(cfg)
    _load_dotenv_now()

    price_ids = setup_stripe_products(cfg)
    save_price_ids(price_ids)

    init_database()
    create_admin(cfg)

    launch_server(cfg)


if __name__ == "__main__":
    main()
