"""Push alerts for brand-new postings. Every channel is optional and configured by env vars.

TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID   instant phone push (recommended)
WEBHOOK_URL                             Slack or Discord incoming webhook
SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, ALERT_EMAIL_TO   email (e.g. Gmail app password)
"""
from __future__ import annotations

import json
import os
import smtplib
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

WP_LABEL = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "Office", "": ""}


def _line(j: dict) -> str:
    wp = WP_LABEL.get(j["workplace"], "")
    where = j["location"] or j["region"].title()
    return f"{j['company']} — {j['title']}\n{where}{' · ' + wp if wp else ''}\n{j['url']}"


def _post(url: str, body: dict) -> None:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except urllib.error.HTTPError as e:
        # Give the service's reason (e.g. "chat not found"), never the URL: it holds the bot token.
        detail = e.read().decode("utf-8", "replace")[:200]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from None


def telegram(jobs: list[dict]) -> None:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    for j in jobs[:25]:  # one message per job so each is tappable
        _post(f"https://api.telegram.org/bot{token}/sendMessage",
              {"chat_id": chat, "text": "🆕 " + _line(j), "disable_web_page_preview": True})
    if len(jobs) > 25:
        _post(f"https://api.telegram.org/bot{token}/sendMessage",
              {"chat_id": chat, "text": f"…and {len(jobs) - 25} more on the board."})


def webhook(jobs: list[dict]) -> None:
    url = os.getenv("WEBHOOK_URL")
    if not url:
        return
    text = "New design roles:\n\n" + "\n\n".join(_line(j) for j in jobs[:20])
    key = "content" if "discord" in urllib.parse.urlparse(url).netloc else "text"
    _post(url, {key: text[:1900]})


def email(jobs: list[dict]) -> None:
    host, to = os.getenv("SMTP_HOST"), os.getenv("ALERT_EMAIL_TO")
    if not (host and to):
        return
    msg = EmailMessage()
    msg["Subject"] = f"{len(jobs)} new design role{'s' if len(jobs) != 1 else ''}: " + \
        ", ".join(dict.fromkeys(j["company"] for j in jobs))[:120]
    msg["From"] = os.getenv("SMTP_USER", to)
    msg["To"] = to
    msg.set_content("\n\n".join(_line(j) for j in jobs))
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=30) as s:
        s.starttls()
        if os.getenv("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)


def configured() -> list[str]:
    on = []
    if os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"):
        on.append("telegram")
    if os.getenv("WEBHOOK_URL"):
        on.append("webhook")
    if os.getenv("SMTP_HOST") and os.getenv("ALERT_EMAIL_TO"):
        on.append("email")
    return on


def send(jobs: list[dict]) -> list[str]:
    """Send to every configured channel; return a list of channel errors (never raises)."""
    errors = []
    if not jobs:
        return errors
    for fn in (telegram, webhook, email):
        try:
            fn(jobs)
        except Exception as e:  # an alert failing must not lose the scan
            errors.append(f"{fn.__name__}: {e}")
    return errors
