"""Alert delivery. Credentials come from the environment. Nothing here stores a secret."""

from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

logger = logging.getLogger("setu.alerts")


@dataclass
class Alert:
    level: str
    title: str
    body: str


def _smtp_transport(host: str, port: int, user: str, password: str, recipient: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["To"] = recipient
    message["From"] = user or recipient
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        if user and password:
            smtp.starttls()
            smtp.login(user, password)
        smtp.send_message(message)


def _telegram_transport(token: str, chat: str, text: str) -> None:
    import httpx

    httpx.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat, "text": text},
        timeout=20,
    )


class AlertHook:
    """Send an alert by email and Telegram when those credentials exist.

    With no credentials the hook writes a log line and reports log_only.
    Tokens and passwords are not written to the log or the status.
    """

    def __init__(
        self,
        email: str = "",
        smtp_host: str = "",
        smtp_port: int = 587,
        smtp_user: str = "",
        smtp_password: str = "",
        telegram_token: str = "",
        telegram_chat: str = "",
        email_transport=None,
        telegram_transport=None,
    ) -> None:
        self.email = email.strip()
        self.smtp_host = smtp_host.strip()
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user.strip()
        self.smtp_password = smtp_password
        self.telegram_token = telegram_token.strip()
        self.telegram_chat = telegram_chat.strip()
        self.email_transport = email_transport or _smtp_transport
        self.telegram_transport = telegram_transport or _telegram_transport

    @classmethod
    def from_env(cls) -> "AlertHook":
        port_text = os.environ.get("SETU_SMTP_PORT", "").strip() or "587"
        try:
            port = int(port_text)
        except ValueError:
            port = 587
        return cls(
            email=os.environ.get("SETU_ALERT_EMAIL", ""),
            smtp_host=os.environ.get("SETU_SMTP_HOST", ""),
            smtp_port=port,
            smtp_user=os.environ.get("SETU_SMTP_USER", ""),
            smtp_password=os.environ.get("SETU_SMTP_PASSWORD", ""),
            telegram_token=os.environ.get("SETU_TELEGRAM_BOT_TOKEN", ""),
            telegram_chat=os.environ.get("SETU_TELEGRAM_CHAT_ID", ""),
        )

    def email_ready(self) -> bool:
        return bool(self.email and self.smtp_host)

    def telegram_ready(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat)

    def mode(self) -> str:
        if self.email_ready() and self.telegram_ready():
            return "email_and_telegram"
        if self.email_ready() or self.telegram_ready():
            return "partial"
        return "log_only"

    def send(self, alert: Alert) -> dict[str, str | bool]:
        logger.warning("%s %s", alert.level, alert.title)
        status: dict[str, str | bool] = {"log": "written", "mode": self.mode(), "delivered": False}
        if not self.email:
            status["email"] = "unset"
        elif not self.smtp_host:
            status["email"] = "incomplete"
        else:
            self.email_transport(
                self.smtp_host,
                self.smtp_port,
                self.smtp_user,
                self.smtp_password,
                self.email,
                alert.title,
                alert.body,
            )
            status["email"] = "sent"
            status["delivered"] = True
        if not self.telegram_token and not self.telegram_chat:
            status["telegram"] = "unset"
        elif not self.telegram_ready():
            status["telegram"] = "incomplete"
        else:
            self.telegram_transport(self.telegram_token, self.telegram_chat, f"{alert.title}\n{alert.body}")
            status["telegram"] = "sent"
            status["delivered"] = True
        return status
