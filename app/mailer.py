"""
Email delivery for LeadFlow Pro.
Uses SMTP (works with Gmail, SendGrid, Mailgun, any provider).
"""
import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path

logger = logging.getLogger(__name__)


def _smtp_config():
    return (
        os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        int(os.environ.get("SMTP_PORT", "587")),
        os.environ.get("SMTP_USER", ""),
        os.environ.get("SMTP_PASS", ""),
    )


def send_email(to_email: str, subject: str, body_html: str, attachments: list = None):
    host, port, user, password = _smtp_config()
    from_email = os.environ.get("FROM_EMAIL", user)
    from_name  = os.environ.get("FROM_NAME", "LeadFlow Pro")

    if not user or not password:
        logger.warning("SMTP not configured — skipping email to %s", to_email)
        return

    msg = MIMEMultipart()
    msg["From"]    = f"{from_name} <{from_email}>"
    msg["To"]      = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body_html, "html"))

    for filepath in (attachments or []):
        path = Path(filepath)
        if path.exists():
            with open(path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={path.name}")
            msg.attach(part)

    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(user, password)
        smtp.sendmail(from_email, to_email, msg.as_string())

    logger.info("Email sent → %s | %s", to_email, subject)


# ── Welcome email ────────────────────────────────────────────────────────────

def send_welcome_email(email: str, plan: str):
    business_name = os.environ.get("BUSINESS_NAME", "LeadFlow Pro")
    site_url      = os.environ.get("SITE_URL", "http://localhost:5000")

    plan_blurb = {
        "starter": "50 pre-scored Tier A leads every Monday",
        "pro":     "200 leads per week across all tiers (A, B & C)",
        "agency":  "500 leads per week — full data + priority processing",
    }.get(plan, "fresh leads every Monday")

    body = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#1e293b">
      <div style="background:#2563eb;padding:32px;text-align:center;border-radius:8px 8px 0 0">
        <h1 style="color:#fff;margin:0">Welcome to {business_name}!</h1>
      </div>
      <div style="padding:32px;background:#fff;border:1px solid #e2e8f0;border-radius:0 0 8px 8px">
        <p>Hi there,</p>
        <p>You're now subscribed to the <strong>{plan.title()} Plan</strong> —
           {plan_blurb}.</p>
        <h3 style="color:#2563eb">What happens next:</h3>
        <ol>
          <li>Every <strong>Monday at 8 AM</strong>, our system scrapes fresh lead data.</li>
          <li>Leads are scored, ranked, and emailed to you as a ready-to-import CSV.</li>
          <li>You can also log in to download past batches any time.</li>
        </ol>
        <div style="text-align:center;margin:32px 0">
          <a href="{site_url}/dashboard"
             style="background:#2563eb;color:#fff;padding:14px 32px;
                    text-decoration:none;border-radius:6px;font-weight:bold">
            View Your Dashboard
          </a>
        </div>
        <p style="color:#64748b;font-size:13px">
          Questions? Just reply to this email.<br>
          — The {business_name} Team
        </p>
      </div>
    </div>
    """
    send_email(email, f"Welcome to {business_name} — your leads start Monday!", body)


# ── Weekly leads email ───────────────────────────────────────────────────────

def send_leads_email(to_email: str, plan: str, csv_path: str,
                     run_id: str, tier_a: int, tier_b: int, tier_c: int):
    from datetime import datetime
    business_name = os.environ.get("BUSINESS_NAME", "LeadFlow Pro")
    site_url      = os.environ.get("SITE_URL", "http://localhost:5000")
    date_str      = datetime.now().strftime("%B %d, %Y")

    total = tier_a + tier_b + tier_c
    summary = {
        "starter": f"<strong>{tier_a}</strong> hot Tier A leads",
        "pro":     f"<strong>{total}</strong> leads ({tier_a} hot, {tier_b} warm, {tier_c} cold)",
        "agency":  f"<strong>{total}</strong> leads ({tier_a} hot, {tier_b} warm, {tier_c} cold)",
    }.get(plan, f"{total} leads")

    body = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;color:#1e293b">
      <div style="background:#2563eb;padding:32px;text-align:center;border-radius:8px 8px 0 0">
        <h1 style="color:#fff;margin:0">Your Weekly Leads Are Ready!</h1>
        <p style="color:#bfdbfe;margin:8px 0 0">Week of {date_str}</p>
      </div>
      <div style="padding:32px;background:#fff;border:1px solid #e2e8f0;border-radius:0 0 8px 8px">
        <div style="background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;padding:20px;margin-bottom:24px">
          <h2 style="margin-top:0;color:#0369a1">This Week's Batch</h2>
          <p style="font-size:18px">{summary}</p>
          <p>Your leads CSV is <strong>attached to this email</strong>. Open it in Excel or
             import directly into your CRM.</p>
        </div>
        <h3>Lead Tiers Explained:</h3>
        <table style="width:100%;border-collapse:collapse">
          <tr style="background:#f8fafc">
            <td style="padding:10px;border:1px solid #e2e8f0"><strong>Tier A — Hot</strong></td>
            <td style="padding:10px;border:1px solid #e2e8f0">High score + explicit funding interest. Call these first.</td>
          </tr>
          <tr>
            <td style="padding:10px;border:1px solid #e2e8f0"><strong>Tier B — Warm</strong></td>
            <td style="padding:10px;border:1px solid #e2e8f0">Qualified businesses with moderate interest signals.</td>
          </tr>
          <tr style="background:#f8fafc">
            <td style="padding:10px;border:1px solid #e2e8f0"><strong>Tier C — Cold</strong></td>
            <td style="padding:10px;border:1px solid #e2e8f0">MCA-friendly businesses, no explicit interest detected yet.</td>
          </tr>
        </table>
        <div style="text-align:center;margin:32px 0">
          <a href="{site_url}/dashboard"
             style="background:#2563eb;color:#fff;padding:14px 32px;
                    text-decoration:none;border-radius:6px;font-weight:bold">
            View Dashboard &amp; Download
          </a>
        </div>
        <p style="color:#64748b;font-size:12px;text-align:center">
          You're receiving this because you subscribed to {business_name}.<br>
          <a href="{site_url}" style="color:#64748b">Manage subscription</a>
        </p>
      </div>
    </div>
    """

    attachments = [csv_path] if Path(csv_path).exists() else []
    send_email(
        to_email,
        f"[{business_name}] Your Weekly MCA Leads — {date_str}",
        body,
        attachments=attachments,
    )
