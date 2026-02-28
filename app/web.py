"""
Flask web application for LeadFlow Pro.
Routes: landing page, pricing, Stripe checkout, webhook, login, dashboard, admin.
"""
import json
import logging
import os
from pathlib import Path

import stripe
from flask import (Flask, abort, flash, redirect, render_template,
                   request, send_from_directory, session, url_for, jsonify)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from werkzeug.security import check_password_hash

logger = logging.getLogger(__name__)


# ── Flask-Login user wrapper ─────────────────────────────────────────────────

class User(UserMixin):
    def __init__(self, row):
        self.id           = row["id"]
        self.email        = row["email"]
        self.name         = row["name"] or ""
        self.is_admin_user = bool(row["is_admin"])
        self.plan         = row["plan"]
        self.status       = row["status"]

    def get_id(self):
        return str(self.id)


# ── App factory ──────────────────────────────────────────────────────────────

def create_app():
    base = Path(__file__).parent.parent
    app = Flask(
        __name__,
        template_folder=str(base / "templates"),
        static_folder=str(base / "static"),
    )
    app.secret_key = os.environ.get("SECRET_KEY", "change-me-please")
    stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Please log in to access that page."

    from . import database as db

    @login_manager.user_loader
    def load_user(user_id):
        row = db.get_user_by_id(int(user_id))
        return User(row) if row else None

    # ── Context helpers ──────────────────────────────────────────────────

    def _ctx():
        return {
            "business_name": os.environ.get("BUSINESS_NAME", "LeadFlow Pro"),
            "site_url":      os.environ.get("SITE_URL", "http://localhost:5000"),
        }

    def _price_ids():
        return {
            "starter": os.environ.get("STRIPE_PRICE_STARTER", ""),
            "pro":     os.environ.get("STRIPE_PRICE_PRO", ""),
            "agency":  os.environ.get("STRIPE_PRICE_AGENCY", ""),
        }

    # ── Public routes ────────────────────────────────────────────────────

    @app.route("/")
    def index():
        return render_template("index.html", **_ctx())

    @app.route("/pricing")
    def pricing():
        return render_template("pricing.html",
                               pk=os.environ.get("STRIPE_PUBLISHABLE_KEY", ""),
                               **_ctx())

    @app.route("/checkout/<plan>")
    def checkout(plan):
        prices   = _price_ids()
        price_id = prices.get(plan)
        if not price_id:
            flash("That plan is not available yet. Please contact us.", "error")
            return redirect(url_for("pricing"))

        site_url = os.environ.get("SITE_URL", "http://localhost:5000")
        try:
            cs = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=[{"price": price_id, "quantity": 1}],
                mode="subscription",
                success_url=(
                    f"{site_url}/checkout/success"
                    "?session_id={CHECKOUT_SESSION_ID}"
                ),
                cancel_url=f"{site_url}/pricing",
                metadata={"plan": plan},
            )
            return redirect(cs.url, code=303)
        except stripe.error.StripeError as exc:
            logger.error("Stripe checkout error: %s", exc)
            flash("Payment setup failed — please try again or contact support.", "error")
            return redirect(url_for("pricing"))

    @app.route("/checkout/success")
    def checkout_success():
        return render_template("checkout_success.html", **_ctx())

    # ── Stripe webhook ───────────────────────────────────────────────────

    @app.route("/webhook/stripe", methods=["POST"])
    def stripe_webhook():
        payload = request.get_data()
        sig     = request.headers.get("Stripe-Signature", "")
        secret  = os.environ.get("STRIPE_WEBHOOK_SECRET", "")

        try:
            if secret:
                event = stripe.Webhook.construct_event(payload, sig, secret)
            else:
                event = json.loads(payload)
        except Exception as exc:
            logger.error("Webhook parse error: %s", exc)
            return jsonify(error=str(exc)), 400

        _handle_event(event, db)
        return jsonify(ok=True)

    def _handle_event(event, db):
        etype = event.get("type", "")
        obj   = event.get("data", {}).get("object", {})

        if etype == "checkout.session.completed":
            email      = (obj.get("customer_details") or {}).get("email", "")
            cust_id    = obj.get("customer", "")
            sub_id     = obj.get("subscription", "")
            plan       = (obj.get("metadata") or {}).get("plan", "starter")
            if email:
                db.create_or_get_user(email)
                db.update_user_subscription(email, cust_id, sub_id, plan, "active")
                logger.info("New subscriber: %s (%s)", email, plan)
                try:
                    from .mailer import send_welcome_email
                    send_welcome_email(email, plan)
                except Exception as exc:
                    logger.warning("Welcome email failed: %s", exc)

        elif etype in ("customer.subscription.deleted", "customer.subscription.paused"):
            cust_id = obj.get("customer", "")
            user    = db.get_user_by_stripe_customer(cust_id)
            if user:
                db.update_user_subscription(
                    user["email"], cust_id,
                    user["stripe_subscription_id"],
                    user["plan"], "cancelled"
                )
                logger.info("Subscription cancelled: %s", user["email"])

        elif etype == "customer.subscription.resumed":
            cust_id = obj.get("customer", "")
            user    = db.get_user_by_stripe_customer(cust_id)
            if user:
                db.update_user_subscription(
                    user["email"], cust_id,
                    user["stripe_subscription_id"],
                    user["plan"], "active"
                )

    # ── Auth routes ──────────────────────────────────────────────────────

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("admin" if current_user.is_admin_user else "dashboard"))

        if request.method == "POST":
            email    = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            row      = db.get_user_by_email(email)

            if row and row["password_hash"] and \
               check_password_hash(row["password_hash"], password):
                user = User(row)
                login_user(user, remember=True)
                next_page = request.args.get("next")
                if not next_page or not next_page.startswith("/"):
                    next_page = url_for("admin" if user.is_admin_user else "dashboard")
                return redirect(next_page)

            flash("Invalid email or password.", "error")

        return render_template("login.html", **_ctx())

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("index"))

    # ── Subscriber dashboard ─────────────────────────────────────────────

    @app.route("/dashboard")
    @login_required
    def dashboard():
        if current_user.is_admin_user:
            return redirect(url_for("admin"))

        batches = db.get_recent_batches(limit=12)
        plan_limits = {"starter": 50, "pro": 200, "agency": 500}
        weekly_limit = plan_limits.get(current_user.plan, 0)

        return render_template("dashboard.html",
                               batches=batches,
                               weekly_limit=weekly_limit,
                               **_ctx())

    @app.route("/download/<run_id>/<tier>")
    @login_required
    def download_leads(run_id, tier):
        if tier not in ("all", "A", "B", "C"):
            abort(404)

        with db.get_db() as conn:
            batch = conn.execute(
                "SELECT * FROM lead_batches WHERE run_id = ?", (run_id,)
            ).fetchone()
        if not batch:
            abort(404)

        output_dir = Path(batch["output_dir"])
        filename   = "all_leads.csv" if tier == "all" else f"tier_{tier}_leads.csv"

        if not (output_dir / filename).exists():
            flash("File not found for that batch.", "error")
            return redirect(url_for("dashboard"))

        return send_from_directory(str(output_dir), filename, as_attachment=True)

    # ── Admin panel ──────────────────────────────────────────────────────

    @app.route("/admin")
    @login_required
    def admin():
        if not current_user.is_admin_user:
            abort(403)

        users             = db.get_all_users()
        batches           = db.get_recent_batches(limit=20)
        subscriber_count  = db.get_subscriber_count()
        monthly_revenue   = db.get_monthly_revenue()
        target            = 1000

        return render_template("admin.html",
                               users=users,
                               batches=batches,
                               subscriber_count=subscriber_count,
                               monthly_revenue=monthly_revenue,
                               revenue_target=target,
                               **_ctx())

    @app.route("/admin/run-scraper", methods=["POST"])
    @login_required
    def admin_run_scraper():
        if not current_user.is_admin_user:
            abort(403)
        import threading
        from .scheduler import run_scraper_and_deliver
        t = threading.Thread(target=run_scraper_and_deliver, daemon=True)
        t.start()
        flash("Scraper job started in the background. Check back in a few minutes.", "success")
        return redirect(url_for("admin"))

    # Simple placeholder legal pages
    @app.route("/privacy")
    def privacy():
        ctx = _ctx()
        return f"""<html><body style="font-family:sans-serif;max-width:700px;margin:40px auto;padding:20px">
        <h1>{ctx['business_name']} — Privacy Policy</h1>
        <p>We collect only the email address you provide at checkout. We never sell or share
        your personal data. Lead data consists of publicly available business information only.
        Contact us with any questions.</p>
        <a href="/">← Home</a></body></html>"""

    @app.route("/terms")
    def terms():
        ctx = _ctx()
        return f"""<html><body style="font-family:sans-serif;max-width:700px;margin:40px auto;padding:20px">
        <h1>{ctx['business_name']} — Terms of Service</h1>
        <p>By subscribing you agree to use lead data for lawful business purposes only.
        Subscriptions auto-renew monthly. Cancel any time from your email or by contacting support.
        All lead data is sourced from publicly available sources. No refunds after leads are delivered.</p>
        <a href="/">← Home</a></body></html>"""

    return app
