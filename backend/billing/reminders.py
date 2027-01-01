"""Renewal reminders by email (SMTP). Run daily: python scripts/send_renewal_reminders.py. The payment providers also send their own emails;
enable those in the Stripe/Razorpay dashboards."""
import logging, smtplib
from datetime import timedelta
from email.message import EmailMessage
from billing.invoice import money
from billing.service import parse_dt
log = logging.getLogger("shiv.billing")

def smtp_send(s, to, subject, body):
    m = EmailMessage(); m["From"], m["To"], m["Subject"] = s.smtp_from or s.smtp_user, to, subject; m.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as c:
        c.starttls()
        if s.smtp_user: c.login(s.smtp_user, s.smtp_password)
        c.send_message(m)

def send_renewal_reminders(s, repo, now, send=smtp_send):
    """Returns counts. A reminder is recorded only after a successful send, and only once per billing period."""
    if not s.smtp_host: return {"skipped": "smtp_not_configured", "sent": 0, "failed": 0}
    sent = failed = 0
    for sub in repo.due_reminders(now.isoformat(), (now + timedelta(days=s.reminder_days)).isoformat()):
        end = parse_dt(sub["current_period_end"])
        if sub.get("last_reminder_for") and parse_dt(sub["last_reminder_for"]) == end: continue
        try:
            to = repo.get_user_email(sub["user_id"])
            if not to: continue
            body = (f"Hello,\n\nYour SHIV AI {sub['plan_id'].title()} subscription renews on {end.strftime('%d %b %Y')}"
                    + (f" for {money(sub['amount_minor'], sub['currency'])}." if sub.get("amount_minor") else ".")
                    + f"\n\nTo change or cancel it, open {s.app_url}/app/billing before that date.\n\nSHIV AI")
            send(s, to, "Your SHIV AI subscription renews soon", body); repo.mark_reminded(sub["user_id"], sub["current_period_end"]); sent += 1
        except Exception as e:
            failed += 1; log.error("reminder failed: %s", type(e).__name__)
    return {"sent": sent, "failed": failed}
