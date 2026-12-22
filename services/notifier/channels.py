"""The two V1 channels: Telegram (Bot API over HTTPS) and e-mail (SMTP). WhatsApp / SMS: V2 (paid providers).

Telegram uses long polling (getUpdates): the site server needs no public address. Secrets come from the
environment only (TELEGRAM_BOT_TOKEN, SMTP_PASSWORD), never from the database or a file in the repo.
"""

from __future__ import annotations

import json
import smtplib
import ssl
from email.message import EmailMessage

import httpx


class ChannelError(Exception):
    """A message could not be sent; the text goes to the delivery log."""


class Telegram:
    def __init__(self, token: str, client: httpx.Client | None = None, timeout_s: float = 30):
        self.base = f"https://api.telegram.org/bot{token}"
        self.http = client or httpx.Client(timeout=timeout_s)

    def _call(self, method: str, **kw) -> dict:
        try:
            r = self.http.post(f"{self.base}/{method}", **kw)
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ChannelError(f"telegram {method}: {type(e).__name__}") from None   # never log the URL (token)
        if not body.get("ok"):
            raise ChannelError(f"telegram {method}: {body.get('description', r.status_code)}")
        return body["result"]

    def send_photo(self, chat_id: int, photo: bytes | None, caption: str, keyboard: dict | None) -> int:
        """Returns the message id. Without a photo (evidence missing), a text message."""
        markup = {"reply_markup": json.dumps(keyboard)} if keyboard else {}
        if photo is None:
            msg = self._call("sendMessage", data={"chat_id": chat_id, "text": caption, **markup})
        else:
            msg = self._call("sendPhoto", data={"chat_id": chat_id, "caption": caption[:1024], **markup},
                             files={"photo": ("alerte.jpg", photo, "image/jpeg")})
        return msg["message_id"]

    def send_text(self, chat_id: int, text: str) -> None:
        self._call("sendMessage", data={"chat_id": chat_id, "text": text})

    def edit_keyboard(self, chat_id: int, message_id: int, keyboard: dict | None) -> None:
        self._call("editMessageReplyMarkup", data={"chat_id": chat_id, "message_id": message_id,
                                                   "reply_markup": json.dumps(keyboard or {"inline_keyboard": []})})

    def answer(self, callback_id: str, text: str) -> None:
        self._call("answerCallbackQuery", data={"callback_query_id": callback_id, "text": text[:200]})

    def updates(self, offset: int, wait_s: int = 25) -> list[dict]:
        return self._call("getUpdates", data={"offset": offset, "timeout": wait_s,
                                              "allowed_updates": json.dumps(["message", "callback_query"])},
                          timeout=wait_s + 10)


class Mailer:
    def __init__(self, host: str, port: int, user: str, password: str, sender: str, starttls: bool = True,
                 timeout_s: float = 20):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.sender, self.starttls, self.timeout_s = sender, starttls, timeout_s

    def send(self, to: str, subject: str, body: str, image: bytes | None) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        if image is not None:
            msg.add_attachment(image, maintype="image", subtype="jpeg", filename="alerte.jpg")
        try:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout_s) as s:
                if self.starttls:
                    s.starttls(context=ssl.create_default_context())
                if self.user:
                    s.login(self.user, self.password)
                s.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            raise ChannelError(f"e-mail: {type(e).__name__}: {e}") from None
