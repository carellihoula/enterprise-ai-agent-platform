"""SMTP email delivery service for password resets and workspace invitations."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import get_settings
from app.services.instance_settings import smtp_config

logger = logging.getLogger(__name__)

# [Implicit TLS] Port 465 (SMTPS) expects TLS from the first byte; STARTTLS there would hang
IMPLICIT_TLS_PORT = 465


def _open_smtp(host: str, port: int, use_tls: bool) -> smtplib.SMTP:
    """Opens an encrypted or plain connection to the SMTP server, depending on its port.

    Args:
        host (str): SMTP server hostname.
        port (int): SMTP server port. 465 always uses implicit TLS.
        use_tls (bool): Whether to upgrade a plain connection with STARTTLS (port 587).

    Returns:
        smtplib.SMTP: The open connection, ready for login and sending.

    Raises:
        OSError: If the server cannot be reached.
        smtplib.SMTPException: If the TLS handshake or STARTTLS upgrade fails.
        ssl.SSLError: If the server's certificate cannot be verified.
    """
    # [Security] Verify the server certificate: the stdlib default context does not, which
    # would let anyone on the network read the SMTP password and password-reset links
    context = ssl.create_default_context()
    if port == IMPLICIT_TLS_PORT:
        return smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    server = smtplib.SMTP(host, port, timeout=10)
    if use_tls:
        try:
            server.starttls(context=context)
        except Exception:
            server.close()
            raise
    return server


def send_email(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> bool:
    """Sends a transactional email via the configured SMTP server.

    Args:
        to_email (str): Recipient email address.
        subject (str): Email subject line.
        text_body (str): Plain-text fallback body.
        html_body (str | None, optional): Optional HTML alternative body. Defaults to None.

    Returns:
        bool: True if the email was accepted by the SMTP server, False otherwise.
    """
    smtp = smtp_config()
    if not smtp.ready:
        logger.warning("[Email] No email server is configured; skipping email delivery.")
        return False

    msg = EmailMessage()
    msg["From"] = smtp.from_address
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        with _open_smtp(smtp.host, smtp.port, smtp.use_tls) as server:
            if smtp.username and smtp.password:
                server.login(smtp.username, smtp.password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.error(f"[Email] Failed to send email to '{to_email}': {exc}")
        return False


def send_verification_email(to_email: str, verification_token: str) -> bool:
    """Sends an email address verification link to a newly registered local user.

    Args:
        to_email (str): Target user email address.
        verification_token (str): Raw single-use verification token valid for 24 hours.

    Returns:
        bool: True if the email was delivered to SMTP, False otherwise.
    """
    settings = get_settings()
    base_url = settings.frontend_url.rstrip("/")
    verify_url = f"{base_url}/?{urlencode({'verify_token': verification_token})}"

    subject = "Verify your email — Enterprise AI Agent Platform"
    text_body = (
        "Welcome! Please confirm your email address to activate your account.\n\n"
        f"Click this link to verify your email (valid for 24 hours):\n{verify_url}\n\n"
        "If you did not create an account, you can safely ignore this email."
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#1f2328;">
      <h2 style="margin:0 0 12px;font-size:18px;">Verify your email address</h2>
      <p style="margin:0 0 16px;color:#59636e;font-size:14px;">
        Click the button below to confirm your email address and activate your account (valid for 24 hours).
      </p>
      <p style="margin:0 0 20px;">
        <a href="{verify_url}" style="display:inline-block;padding:10px 18px;background:#1f2328;color:#ffffff;text-decoration:none;border-radius:6px;font-size:14px;font-weight:500;">
          Verify email
        </a>
      </p>
      <p style="margin:0;color:#59636e;font-size:12px;">
        If you did not create an account, you can safely ignore this email.
      </p>
    </div>
    """
    return send_email(to_email=to_email, subject=subject, text_body=text_body, html_body=html_body)


def send_password_reset_email(to_email: str, reset_token: str) -> bool:
    """Sends a password reset link and verification token to the user's email address.

    Args:
        to_email (str): Target user email address.
        reset_token (str): Raw single-use reset token valid for 30 minutes.

    Returns:
        bool: True if the email was delivered to SMTP, False otherwise.
    """
    settings = get_settings()
    base_url = settings.frontend_url.rstrip("/")
    reset_url = f"{base_url}/?{urlencode({'reset_token': reset_token})}"

    subject = "Reset your password — Enterprise AI Agent Platform"
    text_body = (
        "You requested a password reset.\n\n"
        f"Click this link to set a new password (valid for 30 minutes):\n{reset_url}\n\n"
        "If you did not request this, you can safely ignore this email."
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#1f2328;">
      <h2 style="margin:0 0 12px;font-size:18px;">Reset your password</h2>
      <p style="margin:0 0 16px;color:#59636e;font-size:14px;">
        Click the button below to choose a new password (this link is valid for 30 minutes).
      </p>
      <p style="margin:0 0 20px;">
        <a href="{reset_url}" style="display:inline-block;padding:10px 18px;background:#1f2328;color:#ffffff;text-decoration:none;border-radius:6px;font-size:14px;font-weight:500;">
          Reset password
        </a>
      </p>
      <p style="margin:0;color:#59636e;font-size:12px;">
        If you did not request a password reset, you can safely ignore this email.
      </p>
    </div>
    """
    return send_email(to_email=to_email, subject=subject, text_body=text_body, html_body=html_body)


def send_workspace_invitation_email(
    to_email: str,
    workspace_name: str,
    role: str,
    invite_token: str,
) -> bool:
    """Sends a workspace invitation link to a colleague's email address.

    Args:
        to_email (str): Invited recipient email address.
        workspace_name (str): Target workspace display name.
        role (str): Assigned RBAC role.
        invite_token (str): Raw invitation token valid for 7 days.

    Returns:
        bool: True if the email was delivered to SMTP, False otherwise.
    """
    settings = get_settings()
    base_url = settings.frontend_url.rstrip("/")
    invite_url = f"{base_url}/?{urlencode({'invite_token': invite_token})}"

    subject = f"Invitation to join {workspace_name} — Enterprise AI Agent Platform"
    text_body = (
        f"You have been invited to join the '{workspace_name}' workspace with the '{role}' role.\n\n"
        f"Click this link to accept the invitation (valid for 7 days):\n{invite_url}"
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#1f2328;">
      <h2 style="margin:0 0 12px;font-size:18px;">Invitation to join {workspace_name}</h2>
      <p style="margin:0 0 16px;color:#59636e;font-size:14px;">
        You have been invited with the <strong>{role}</strong> role.
      </p>
      <p style="margin:0 0 20px;">
        <a href="{invite_url}" style="display:inline-block;padding:10px 18px;background:#1f2328;color:#ffffff;text-decoration:none;border-radius:6px;font-size:14px;font-weight:500;">
          Join workspace
        </a>
      </p>
      <p style="margin:0;color:#59636e;font-size:12px;">
        This invitation link is valid for 7 days.
      </p>
    </div>
    """
    return send_email(to_email=to_email, subject=subject, text_body=text_body, html_body=html_body)
