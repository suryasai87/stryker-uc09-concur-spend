"""Notification service: outbox rows delivered through a Teams adapter (Adaptive Card to TEAMS_WEBHOOK_URL) or an
email adapter (SMTP_HOST / SMTP_FROM / SMTP_TO). Adapters run only when configured; otherwise the message is
stored with status SIMULATED and shown on the in-app Outbox page.
"""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import requests


def channels() -> dict:
    return {
        "teams": "configured" if os.getenv("TEAMS_WEBHOOK_URL") else "simulated",
        "email": "configured" if (os.getenv("SMTP_HOST") and os.getenv("SMTP_TO")) else "simulated",
    }


def adaptive_card(msg: dict) -> dict:
    return {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard", "version": "1.4",
                "body": [
                    {"type": "TextBlock", "size": "Medium", "weight": "Bolder", "text": msg["subject"]},
                    {"type": "TextBlock", "wrap": True, "text": msg["body"]},
                    {"type": "FactSet", "facts": [{"title": "Kind", "value": msg["kind"]}, {"title": "To", "value": msg["recipient"]},
                                                  {"title": "Entry", "value": msg.get("related_entry_id") or "-"}]},
                ],
            },
        }],
    }


def deliver(msg: dict) -> dict:
    """Return msg with status SENT / FAILED / SIMULATED (+ error)."""
    if msg["channel"] == "TEAMS" and os.getenv("TEAMS_WEBHOOK_URL"):
        try:
            r = requests.post(os.environ["TEAMS_WEBHOOK_URL"], json=adaptive_card(msg), timeout=10)
            r.raise_for_status()
            return {**msg, "status": "SENT"}
        except Exception as e:  # noqa: BLE001
            return {**msg, "status": "FAILED", "error": f"{type(e).__name__}: {e}"[:300]}
    if msg["channel"] == "EMAIL" and os.getenv("SMTP_HOST") and os.getenv("SMTP_TO"):
        try:
            em = EmailMessage()
            em["Subject"] = msg["subject"]
            em["From"] = os.getenv("SMTP_FROM", "uc09-concur-spend@noreply")
            em["To"] = os.environ["SMTP_TO"]
            em.set_content(f"{msg['body']}\n\nRecipient: {msg['recipient']}")
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "25")), timeout=10) as smtp:
                smtp.send_message(em)
            return {**msg, "status": "SENT"}
        except Exception as e:  # noqa: BLE001
            return {**msg, "status": "FAILED", "error": f"{type(e).__name__}: {e}"[:300]}
    return {**msg, "status": "SIMULATED"}
