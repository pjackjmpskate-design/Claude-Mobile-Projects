"""
SQLite database layer for LeadFlow Pro.
Zero-config — stores everything in data/leadflow.db.
"""
import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = Path("data/leadflow.db")


def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                email                 TEXT UNIQUE NOT NULL,
                name                  TEXT DEFAULT '',
                password_hash         TEXT,
                is_admin              INTEGER DEFAULT 0,
                stripe_customer_id    TEXT,
                stripe_subscription_id TEXT,
                plan                  TEXT DEFAULT 'none',
                status                TEXT DEFAULT 'inactive',
                created_at            DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS lead_batches (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id      TEXT NOT NULL UNIQUE,
                tier_a_count INTEGER DEFAULT 0,
                tier_b_count INTEGER DEFAULT 0,
                tier_c_count INTEGER DEFAULT 0,
                total_count  INTEGER DEFAULT 0,
                output_dir   TEXT,
                created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_deliveries (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER REFERENCES users(id),
                batch_id     INTEGER REFERENCES lead_batches(id),
                delivered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                download_count INTEGER DEFAULT 0
            );
        """)


# ── User helpers ────────────────────────────────────────────────────────────

def create_admin(email: str, password: str):
    pw_hash = generate_password_hash(password)
    with get_db() as conn:
        conn.execute("""
            INSERT INTO users (email, password_hash, is_admin, plan, status)
            VALUES (?, ?, 1, 'admin', 'active')
            ON CONFLICT(email) DO UPDATE SET
                password_hash = excluded.password_hash,
                is_admin      = 1,
                status        = 'active'
        """, (email, pw_hash))


def get_user_by_email(email: str):
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(user_id: int):
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_stripe_customer(customer_id: str):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE stripe_customer_id = ?", (customer_id,)
        ).fetchone()


def create_or_get_user(email: str, name: str = ""):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (email, name) VALUES (?, ?)",
            (email, name)
        )
    return get_user_by_email(email)


def update_user_subscription(email: str, customer_id: str, subscription_id: str,
                             plan: str, status: str):
    with get_db() as conn:
        conn.execute("""
            UPDATE users
            SET stripe_customer_id     = ?,
                stripe_subscription_id = ?,
                plan                   = ?,
                status                 = ?
            WHERE email = ?
        """, (customer_id, subscription_id, plan, status, email))


def get_all_active_subscribers():
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE status = 'active' AND is_admin = 0"
        ).fetchall()


def get_all_users():
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM users ORDER BY created_at DESC"
        ).fetchall()


# ── Batch helpers ────────────────────────────────────────────────────────────

def save_batch(run_id: str, tier_a: int, tier_b: int, tier_c: int, output_dir: str):
    total = tier_a + tier_b + tier_c
    with get_db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO lead_batches
                (run_id, tier_a_count, tier_b_count, tier_c_count, total_count, output_dir)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (run_id, tier_a, tier_b, tier_c, total, output_dir))
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM lead_batches WHERE run_id = ?", (run_id,)
        ).fetchone()


def get_recent_batches(limit=10):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM lead_batches ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()


def record_delivery(user_id: int, batch_id: int):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO user_deliveries (user_id, batch_id) VALUES (?, ?)",
            (user_id, batch_id)
        )


# ── Stats helpers ────────────────────────────────────────────────────────────

def get_subscriber_count():
    with get_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE status = 'active' AND is_admin = 0"
        ).fetchone()
        return row["c"] if row else 0


def get_monthly_revenue():
    plan_prices = {"starter": 97, "pro": 197, "agency": 397}
    with get_db() as conn:
        rows = conn.execute(
            "SELECT plan FROM users WHERE status = 'active' AND is_admin = 0"
        ).fetchall()
    return sum(plan_prices.get(r["plan"], 0) for r in rows)
