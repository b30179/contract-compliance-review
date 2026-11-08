"""Opt-in SMTP transport with safe public outcomes and no message/token logging.

Only CONTRACT_REVIEW_SMTP_* variables are read. Both ENABLED and APPROVED must
be "1" before sending. FROM is a bare mailbox; SECURITY is ssl or starttls.
USERNAME (USER is an alias) and PASSWORD are optional but must be supplied as a
pair. The socket timeout defaults to 5 seconds and cannot exceed 10 seconds.
Construction and status checks never contact a server.
"""
from __future__ import annotations

import math
import os
import re
import smtplib
import ssl
from email.message import EmailMessage


_MAILBOX = re.compile(r'[^\s@<>,;:"()\\\[\]]+@[^\s@<>,;:"()\\\[\]]+\.[^\s@<>,;:"()\\\[\]]+')

SAFE_MAIL_FAILURES = frozenset({'连接超时', '认证未通过', '收件方拒绝', '连接中断',
                                '服务器未接受邮件', '连接失败', '发送异常', '配置未就绪',
                                '邮件内容或地址无效', '结果未确认'})


def safe_mail_failure_reason(*, error=None, outcome=None):
    """Only fixed categories cross the persistence boundary; never inspect error text."""
    if error is not None:
        if isinstance(error, TimeoutError):
            return '连接超时'
        if isinstance(error, smtplib.SMTPAuthenticationError):
            return '认证未通过'
        if isinstance(error, smtplib.SMTPRecipientsRefused):
            return '收件方拒绝'
        if isinstance(error, smtplib.SMTPServerDisconnected):
            return '连接中断'
        if isinstance(error, smtplib.SMTPResponseException):
            return '服务器未接受邮件'
        if isinstance(error, OSError):
            return '连接失败'
        return '发送异常'
    if isinstance(outcome, dict):
        reason = outcome.get('message')
        if isinstance(reason, str) and reason in SAFE_MAIL_FAILURES:
            return reason
        if outcome.get('status') == 'not_configured':
            return '配置未就绪'
    return '结果未确认'


class SMTPMailer:
    def __init__(self, *, enabled=False, approved=False, host="", port=587,
                 sender="", username="", password="", security="starttls", timeout=5.0):
        # Keep credentials out of repr, public status, exception text and logs.
        self._enabled = enabled is True
        self._approved = approved is True
        self._host, self._port = host, port
        self._sender, self._username, self._password = sender, username, password
        self._security, self._timeout = security, timeout

    @classmethod
    def from_environment(cls):
        prefix = "CONTRACT_REVIEW_SMTP_"
        try:
            port = int(os.environ.get(prefix + "PORT", "587"))
            timeout = float(os.environ.get(prefix + "TIMEOUT_SECONDS", "5"))
        except (TypeError, ValueError):
            # Invalid dedicated settings are not echoed into a public response.
            port, timeout = 0, 0
        return cls(enabled=os.environ.get(prefix + "ENABLED") == "1",
                   approved=os.environ.get(prefix + "APPROVED") == "1",
                   host=os.environ.get(prefix + "HOST", ""), port=port,
                   sender=os.environ.get(prefix + "FROM", ""),
                   username=os.environ.get(prefix + "USERNAME", os.environ.get(prefix + "USER", "")),
                   password=os.environ.get(prefix + "PASSWORD", ""),
                   security=os.environ.get(prefix + "SECURITY", "starttls").strip().lower(),
                   timeout=timeout)

    @staticmethod
    def _mailbox(value):
        return (isinstance(value, str) and len(value) <= 254
                and not any(ord(char) < 32 or ord(char) == 127 for char in value)
                and _MAILBOX.fullmatch(value) is not None)

    def status(self) -> dict:
        if not self._enabled or not self._approved:
            return {"status": "not_configured", "configured": False,
                    "message": "邮件服务未启用或未获发送授权，未发送邮件。"}
        if not self._host or not self._sender:
            return {"status": "not_configured", "configured": False,
                    "message": "邮件服务配置不完整，未发送邮件。"}
        valid_host = (isinstance(self._host, str) and len(self._host) <= 253
                      and not any(char.isspace() or ord(char) < 32 for char in self._host)
                      and not any(char in self._host for char in "/\\@"))
        valid_port = isinstance(self._port, int) and not isinstance(self._port, bool) and 1 <= self._port <= 65535
        valid_timeout = (isinstance(self._timeout, (int, float)) and not isinstance(self._timeout, bool)
                         and math.isfinite(self._timeout) and 0 < self._timeout <= 10)
        valid_credentials = (isinstance(self._username, str) and isinstance(self._password, str)
                             and bool(self._username) == bool(self._password)
                             and not any(char in self._username for char in "\r\n\x00"))
        if not (valid_host and valid_port and valid_timeout and valid_credentials
                and self._mailbox(self._sender) and isinstance(self._security, str)
                and self._security in {"ssl", "starttls"}):
            return {"status": "unavailable", "configured": False,
                    "message": "邮件服务配置无效，未发送邮件。"}
        return {"status": "ready", "configured": True,
                "message": "邮件传输已配置；发送结果须按实际服务器响应确认。"}

    def send(self, recipient: str, subject: str, body: str) -> dict:
        state = self.status()
        if state["status"] != "ready":
            return {"status": "not_configured" if state["status"] == "not_configured" else "failed",
                    "accepted": False, "message": state["message"] if state["status"] == "not_configured" else '配置未就绪'}
        if (not self._mailbox(recipient) or not isinstance(subject, str)
                or not subject.strip() or len(subject) > 200
                or any(char in subject for char in "\r\n\x00")
                or not isinstance(body, str) or len(body) > 1_000_000):
            return {"status": "failed", "accepted": False,
                    "message": "邮件内容或地址无效"}
        try:
            message = EmailMessage()
            message["From"], message["To"], message["Subject"] = self._sender, recipient, subject
            message.set_content(body)
            context = ssl.create_default_context()
            if self._security == "ssl":
                client = smtplib.SMTP_SSL(self._host, self._port, timeout=self._timeout, context=context)
            else:
                client = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
            with client:
                client.ehlo()
                if self._security == "starttls":
                    client.starttls(context=context)
                    client.ehlo()
                if self._username:
                    client.login(self._username, self._password)
                refused = client.send_message(message, from_addr=self._sender, to_addrs=[recipient])
                if refused:
                    return {"status": "failed", "accepted": False,
                            "message": "收件方拒绝"}
            return {"status": "sent", "accepted": True,
                    "message": "邮件服务器已接受本次发送；这不代表收件箱已实际投递。"}
        except Exception as error:
            # SMTP errors may contain credentials, recipient addresses or body
            # fragments. Never return or log the raw exception or message body.
            return {"status": "failed", "accepted": False,
                    "message": safe_mail_failure_reason(error=error)}
