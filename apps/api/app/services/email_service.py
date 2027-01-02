"""Email service using Resend for transactional emails."""

import logging
import re
from datetime import datetime, timezone
from html import escape
from decimal import Decimal
from typing import Optional

import resend

from app.config import settings

logger = logging.getLogger(__name__)


def _one_line(text: str, limit: int = 60) -> str:
    """A name somebody typed, short and without line breaks: a long one could pass for the e-mail's own text."""
    line = " ".join(text.split())
    return line if len(line) <= limit else line[:limit - 1] + "…"


def _unlinked(text: str) -> str:
    """Mail apps turn `evil.example` into a link by themselves. An invisible space after the dot stops them."""
    return re.sub(r"([.:/@])(?=\S)", "\\1\u200b", text)


class EmailService:
    """Transactional email service powered by Resend.

    Provides professionally designed HTML emails with clean light-theme branding
    aligned with CriptEnv's identity. All emails include plain-text fallbacks.
    """

    def __init__(self):
        self.enabled = bool(settings.RESEND_API_KEY)
        if self.enabled:
            resend.api_key = settings.RESEND_API_KEY

    # ─── Base Template ────────────────────────────────────────────────────────

    @staticmethod
    def _base_template(title: str, content_html: str, preheader: str = "") -> str:
        """Wrap content in a professional light-themed email layout."""
        logo_url = settings.FRONTEND_URL.rstrip("/") + "/images/logocriptenv.png"
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
    <style>
    @media only screen and (max-width: 600px) {{
      .container {{ width: 100% !important; padding: 16px !important; }}
    }}
  </style>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f6;font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;">
  <span style="display:none;font-size:1px;color:#f3f4f6;line-height:1px;max-height:0;max-width:0;opacity:0;overflow:hidden;">{preheader}</span>

  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f3f4f6;">
    <tr>
      <td align="center" style="padding: 40px 16px 24px;">
        <table role="presentation" class="container" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb;">
          <!-- Header -->
          <tr>
            <td style="padding:32px 32px 24px;text-align:center;border-bottom:1px solid #e5e7eb;">
              <img src="{logo_url}" alt="CriptEnv" width="160" style="display:block;margin:0 auto;height:auto;max-width:160px;">
              <div style="font-size:12px;color:#737373;margin-top:8px;letter-spacing:0.8px;text-transform:uppercase;font-weight:500;">
                Zero-Knowledge Secret Management
              </div>
            </td>
          </tr>

          <!-- Content -->
          <tr>
            <td style="padding:32px;">
              {content_html}
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding:24px 32px 32px;border-top:1px solid #e5e7eb;text-align:center;">
              <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
                CriptEnv — Secure by design. Your secrets never leave your device unencrypted.
              </p>
              <p style="margin:0;font-size:12px;color:#9ca3af;">
                Need help? Reply to this email or visit our <a href="{settings.FRONTEND_URL}/support" style="color:#171717;text-decoration:none;">Support Center</a>.
              </p>
              <p style="margin:16px 0 0;font-size:11px;color:#9ca3af;">
                © {datetime.now(timezone.utc).year} CriptEnv. All rights reserved.<br>
                This is an automated message. Please do not reply directly if you require assistance.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    @staticmethod
    def _cta_button(url: str, label: str) -> str:
        """Generate a styled call-to-action button."""
        return f"""
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:28px 0;">
          <tr>
            <td align="center" style="padding:0;text-align:center;">
              <a href="{url}" style="display:block;width:100%;max-width:280px;box-sizing:border-box;margin:0 auto;padding:14px 24px;background-color:#171717;font-size:15px;line-height:20px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:8px;letter-spacing:0.3px;text-align:center;">
                {label}
              </a>
            </td>
          </tr>
        </table>
        """

    @staticmethod
    def _security_box(content: str) -> str:
        """Generate a security notice box."""
        return f"""
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:24px 0;background-color:#f5f5f5;border-left:4px solid #171717;border-radius:6px;">
          <tr>
            <td style="padding:16px 20px;">
              <p style="margin:0;font-size:13px;color:#171717;line-height:1.6;"><strong>Security Notice:</strong> {content}</p>
            </td>
          </tr>
        </table>
        """

    @staticmethod
    def _url_box(url: str) -> str:
        """Generate a styled URL display box."""
        return f"""
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:16px 0;background-color:#f9fafb;border-radius:6px;border:1px solid #e5e7eb;">
          <tr>
            <td style="padding:14px 18px;word-break:break-all;">
              <code style="font-size:13px;color:#171717;">{url}</code>
            </td>
          </tr>
        </table>
        """

    def _send(self, to: str, subject: str, html: str, text: Optional[str] = None) -> Optional[dict]:
        """Send an email via Resend."""
        if not self.enabled:
            return {"id": "dev-mock-email-id", "mock": True}

        params: resend.Emails.SendParams = {
            "from": settings.EMAIL_FROM,
            "to": [to],
            "subject": subject,
            "html": html,
        }
        if text:
            params["text"] = text

        return resend.Emails.send(params)

    def send_alert(self, to: str, html: str, text: str) -> Optional[dict]:
        """Send a rendered expiration alert through the configured provider."""
        return self._send(to, "CriptEnv secret expiration alert", html, text)

    # ─── Email: Password Reset ────────────────────────────────────────────────

    def send_password_reset(self, to: str, reset_url: str, expires_minutes: int = 60) -> Optional[dict]:
        """Send a professionally styled password reset email."""
        expires_text = f"{expires_minutes} minutes" if expires_minutes < 120 else f"{expires_minutes // 60} hours"

        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Reset Your Password</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          We received a request to reset the password for your CriptEnv account (<strong style="color:#111827;">{to}</strong>).
          If you made this request, click the button below to choose a new password.
        </p>
        {self._cta_button(reset_url, "Reset Password")}
        <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
          Or copy and paste this link into your browser:
        </p>
        {self._url_box(reset_url)}
        <p style="margin:16px 0 0;font-size:13px;color:#6b7280;">
          This link expires in <strong style="color:#374151;">{expires_text}</strong> and can only be used once.
        </p>
        {self._security_box("If you did not request a password reset, you can safely ignore this email. Your account remains secure and no changes have been made. If you are concerned, we recommend enabling Two-Factor Authentication in your account settings.")}
        """

        html = self._base_template(
            title="Reset Your CriptEnv Password",
            content_html=content,
            preheader="Reset your CriptEnv password securely."
        )

        text = f"""Reset Your Password — CriptEnv

We received a request to reset the password for your CriptEnv account ({to}).

If you made this request, use the link below to choose a new password:
{reset_url}

This link expires in {expires_text} and can only be used once.

SECURITY NOTICE: If you did not request a password reset, you can safely ignore this email. Your account remains secure and no changes have been made. If you are concerned, we recommend enabling Two-Factor Authentication in your account settings.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Reset your CriptEnv password", html, text)

    # ─── Email: 2FA Enabled ───────────────────────────────────────────────────

    def send_2fa_enabled(self, to: str) -> Optional[dict]:
        """Notify user that Two-Factor Authentication was enabled."""
        content = """
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Two-Factor Authentication Enabled</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          Two-Factor Authentication (2FA) has been successfully enabled on your CriptEnv account.
          From now on, you will be required to enter a verification code from your authenticator app
          every time you sign in on a new device or browser.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          This adds an essential layer of protection to your secrets, ensuring that even if your
          password is compromised, your account remains inaccessible without the second factor.
        </p>
        """ + self._security_box(
            "If you did not enable 2FA yourself, your account may be compromised. "
            "Please <a href=\"" + settings.FRONTEND_URL + "/account/security\" style=\"color:#171717;text-decoration:underline;\">review your security settings</a> immediately "
            "and contact our support team if you need assistance securing your account."
        )

        html = self._base_template(
            title="2FA Enabled — CriptEnv",
            content_html=content,
            preheader="Two-Factor Authentication has been enabled on your account."
        )

        text = f"""Two-Factor Authentication Enabled — CriptEnv

Two-Factor Authentication (2FA) has been successfully enabled on your CriptEnv account.
From now on, you will be required to enter a verification code from your authenticator app every time you sign in on a new device or browser.

This adds an essential layer of protection to your secrets, ensuring that even if your password is compromised, your account remains inaccessible without the second factor.

SECURITY NOTICE: If you did not enable 2FA yourself, your account may be compromised. Please review your security settings immediately at {settings.FRONTEND_URL}/account/security and contact our support team if you need assistance securing your account.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "2FA enabled on your CriptEnv account", html, text)

    # ─── Email: Account Deleted ───────────────────────────────────────────────

    def send_account_deleted(self, to: str) -> Optional[dict]:
        """Notify user that their account has been permanently deleted."""
        content = """
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Account Deleted</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          Your CriptEnv account has been permanently deleted. We're sorry to see you go.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          All data associated with your account — including the projects you owned, with their environments,
          encrypted vault blobs, API keys, and audit logs — has been permanently removed from our systems in accordance with
          our data retention policy. This action is irreversible.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          If you did not initiate this deletion, please contact our security team immediately.
        </p>
        """ + self._security_box(
            "If you believe this deletion was unauthorized, reach out to us at support@criptenv.dev "
            "with your account email and any relevant details. We take account security very seriously."
        )

        html = self._base_template(
            title="Account Deleted — CriptEnv",
            content_html=content,
            preheader="Your CriptEnv account has been permanently deleted."
        )

        text = f"""Account Deleted — CriptEnv

Your CriptEnv account has been permanently deleted. We're sorry to see you go.

All data associated with your account — including the projects you owned, with their environments, encrypted vault blobs, API keys, and audit logs — has been permanently removed from our systems in accordance with our data retention policy. This action is irreversible.

If you did not initiate this deletion, please contact our security team immediately.

SECURITY NOTICE: If you believe this deletion was unauthorized, reach out to us at support@criptenv.dev with your account email and any relevant details. We take account security very seriously.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Your CriptEnv account has been deleted", html, text)

    # ─── Email: Email Verification ────────────────────────────────────────────

    def send_email_verification(self, to: str, verification_url: str, expires_hours: int = 24) -> Optional[dict]:
        """Send a professional email verification message."""
        expires_text = f"{expires_hours} hours" if expires_hours < 48 else f"{expires_hours // 24} days"

        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Welcome to CriptEnv</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          Thanks for joining CriptEnv — the open-source, zero-knowledge secret management platform
          built for developers and teams who take security seriously.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          Before you can start managing your secrets, we need to verify your email address
          (<strong style="color:#111827;">{to}</strong>). This helps us protect your account and
          ensure important security notifications reach you.
        </p>
        {self._cta_button(verification_url, "Verify Email Address")}
        <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
          Or copy and paste this link into your browser:
        </p>
        {self._url_box(verification_url)}
        <p style="margin:16px 0 0;font-size:13px;color:#6b7280;">
          This verification link expires in <strong style="color:#374151;">{expires_text}</strong>.
        </p>
        {self._security_box("If you did not create a CriptEnv account, you can safely ignore this email. No account will be activated and no data will be stored.")}
        <p style="margin:24px 0 0;font-size:14px;color:#6b7280;line-height:1.6;border-top:1px solid #e5e7eb;padding-top:16px;">
          <strong style="color:#374151;">What is CriptEnv?</strong><br>
          CriptEnv is a zero-knowledge secret management platform. Your secrets are encrypted
          client-side with AES-256-GCM before they ever reach our servers. We never see your plaintext.
        </p>
        """

        html = self._base_template(
            title="Verify Your Email — CriptEnv",
            content_html=content,
            preheader="Verify your email to activate your CriptEnv account."
        )

        text = f"""Welcome to CriptEnv

Thanks for joining CriptEnv — the open-source, zero-knowledge secret management platform built for developers and teams who take security seriously.

Before you can start managing your secrets, we need to verify your email address ({to}). This helps us protect your account and ensure important security notifications reach you.

Use the link below to verify your email:
{verification_url}

This verification link expires in {expires_text}.

SECURITY NOTICE: If you did not create a CriptEnv account, you can safely ignore this email. No account will be activated and no data will be stored.

—
What is CriptEnv?
CriptEnv is a zero-knowledge secret management platform. Your secrets are encrypted client-side with AES-256-GCM before they ever reach our servers. We never see your plaintext.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Verify your CriptEnv email address", html, text)

    # ─── Email: Welcome ───────────────────────────────────────────────────────

    def send_welcome(self, to: str, name: str = "") -> Optional[dict]:
        """Send a welcome email to newly verified users."""
        name = _unlinked(_one_line(name))
        greeting = f"Hi {name}," if name else "Hi there,"

        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">You're all set, {escape(name) or "welcome aboard"}!</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          {escape(greeting)} Your email has been verified and your CriptEnv account is now fully active.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          Here's what you can do next:
        </p>
        <ul style="margin:0 0 20px;padding-left:20px;color:#374151;font-size:15px;line-height:1.7;">
          <li>Create your first <strong style="color:#111827;">project</strong> to organize your secrets</li>
          <li>Set up <strong style="color:#111827;">environments</strong> (Production, Staging, Development)</li>
          <li>Push secrets via our <strong style="color:#111827;">CLI</strong> or the web dashboard</li>
          <li>Invite team members and control access with <strong style="color:#111827;">role-based permissions</strong></li>
          <li>Enable <strong style="color:#111827;">Two-Factor Authentication</strong> for extra security</li>
        </ul>
        {self._cta_button(settings.FRONTEND_URL + "/dashboard", "Go to Dashboard")}
        <p style="margin:16px 0 0;font-size:13px;color:#6b7280;line-height:1.6;">
          Need help getting started? Check out our <a href="{settings.FRONTEND_URL}/docs" style="color:#171717;text-decoration:none;">Documentation</a>
          or reach out to our support team anytime.
        </p>
        """

        html = self._base_template(
            title="Welcome to CriptEnv",
            content_html=content,
            preheader="Your CriptEnv account is now active. Here's what to do next."
        )

        text = f"""Welcome to CriptEnv

You're all set, {name or "welcome aboard"}!

Your email has been verified and your CriptEnv account is now fully active.

Here's what you can do next:

• Create your first project to organize your secrets
• Set up environments (Production, Staging, Development)
• Push secrets via our CLI or the web dashboard
• Invite team members and control access with role-based permissions
• Enable Two-Factor Authentication for extra security

Go to your dashboard: {settings.FRONTEND_URL}/dashboard

Need help getting started? Check out our documentation at {settings.FRONTEND_URL}/docs or reach out to our support team anytime.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Welcome to CriptEnv — Your account is ready", html, text)

    # ─── Email: Contribution Thank You ───────────────────────────────────────

    @staticmethod
    def _format_brl(amount: Decimal) -> str:
        """Format a Decimal amount as Brazilian Real for contributor emails."""
        normalized = Decimal(str(amount)).quantize(Decimal("0.01"))
        return f"R$ {normalized:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def send_contribution_thank_you(
        self,
        to: str,
        amount: Decimal,
        name: Optional[str] = None,
        contribution_id: Optional[str] = None,
    ) -> Optional[dict]:
        """Send a bilingual thank-you email after a Pix contribution is paid."""
        amount_text = self._format_brl(amount)
        display_name = _unlinked(_one_line(name or ""))
        greeting_pt = f"Ola, {display_name}!" if display_name else "Ola!"
        greeting_en = f"Hi, {display_name}!" if display_name else "Hi!"
        reference_text = contribution_id or "unavailable"

        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Obrigado por apoiar o CriptEnv</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          {escape(greeting_pt)} Confirmamos sua contribuição Pix de <strong style="color:#111827;">{amount_text}</strong>.
          Seu apoio ajuda a manter o CriptEnv open source, auditavel e comprometido com uma arquitetura
          zero-knowledge para gerenciamento seguro de secrets.
        </p>
        <p style="margin:0 0 20px;font-size:15px;color:#374151;line-height:1.6;">
          Cada contribuição ajuda a cobrir infraestrutura, documentacao, testes e a evolucao do produto
          sem abrir mao da transparencia do projeto.
        </p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:20px 0;background-color:#f9fafb;border-radius:8px;border:1px solid #e5e7eb;">
          <tr>
            <td style="padding:18px 22px;">
              <p style="margin:0 0 8px;font-size:12px;color:#9ca3af;text-transform:uppercase;letter-spacing:0.5px;">Contribuicao / Contribution</p>
              <p style="margin:0;font-size:18px;color:#111827;font-weight:700;">{amount_text}</p>
              <p style="margin:8px 0 0;font-size:12px;color:#6b7280;">Referencia / Reference: {reference_text}</p>
            </td>
          </tr>
        </table>
        <h2 style="margin:28px 0 12px;font-size:18px;font-weight:700;color:#111827;">Thank you for supporting CriptEnv</h2>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          {escape(greeting_en)} Your Pix contribution of <strong style="color:#111827;">{amount_text}</strong> has been confirmed.
          Your support helps keep CriptEnv open source, auditable, and focused on zero-knowledge secret management.
        </p>
        <p style="margin:0;font-size:15px;color:#374151;line-height:1.6;">
          We are grateful to have you helping this project stay independent and useful for developers and teams.
        </p>
        """

        html = self._base_template(
            title="Obrigado pela sua contribuicao — CriptEnv",
            content_html=content,
            preheader="Obrigado por apoiar o CriptEnv / Thank you for supporting CriptEnv."
        )

        text = f"""Obrigado por apoiar o CriptEnv

{greeting_pt}

Confirmamos sua contribuicao Pix de {amount_text}.
Seu apoio ajuda a manter o CriptEnv open source, auditavel e comprometido com uma arquitetura zero-knowledge para gerenciamento seguro de secrets.

Referencia da contribuicao: {reference_text}

Thank you for supporting CriptEnv

{greeting_en}

Your Pix contribution of {amount_text} has been confirmed.
Your support helps keep CriptEnv open source, auditable, and focused on zero-knowledge secret management.

Contribution reference: {reference_text}

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(
            to,
            "Obrigado pela sua contribuição ao CriptEnv / Thank you for supporting CriptEnv",
            html,
            text,
        )

    # ─── Emails: Billing ──────────────────────────────────────────────────────

    _PLAN_NAMES = {"pro": "Pro", "max": "Max"}
    _INTERVALS = {"month": ("mensal", "monthly"), "year": ("anual", "yearly")}

    @staticmethod
    def _day(when: datetime) -> str:
        return when.strftime("%d/%m/%Y")

    def _send_billing(self, to: str, subject: str, pt: list[str], en: list[str]) -> Optional[dict]:
        return self._send_bilingual(to, subject, pt, en, "/account/billing", "Assinatura / Subscription")

    def _send_bilingual(
        self, to: str, subject: str, pt: list[str], en: list[str], path: str, link_label: str
    ) -> Optional[dict]:
        """A plain bilingual e-mail: the Portuguese paragraphs, then the English ones, then the link."""
        url = settings.FRONTEND_URL.rstrip("/") + path
        paragraph = '<p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">{}</p>'
        content = (
            "".join(paragraph.format(escape(line)) for line in pt)
            + '<hr style="border:none;border-top:1px solid #e5e7eb;margin:24px 0;">'
            + "".join(paragraph.format(escape(line)) for line in en)
            + self._cta_button(url, link_label)
        )
        text = "\n\n".join([*pt, "—", *en, url])
        return self._send(to, subject, self._base_template(title=escape(subject), content_html=content), text)

    def send_subscription_confirmed(
        self, to: str, *, plan: str, interval: str, amount: Decimal, starts_at: datetime, period_end: datetime,
    ) -> Optional[dict]:
        name, (cycle_pt, cycle_en), price = self._PLAN_NAMES[plan], self._INTERVALS[interval], self._format_brl(amount)
        return self._send_billing(
            to, f"Assinatura do CriptEnv {name} confirmada / CriptEnv {name} subscription confirmed",
            [f"Recebemos o pagamento de {price} do plano {name} ({cycle_pt}).",
             f"O plano vale de {self._day(starts_at)} a {self._day(period_end)} e renova sozinho."],
            [f"We received your payment of {price} for the {name} plan ({cycle_en}).",
             f"The plan runs from {self._day(starts_at)} to {self._day(period_end)} and renews on its own."],
        )

    def send_payment_failed(self, to: str, *, plan: str, grace_until: datetime) -> Optional[dict]:
        name, day = self._PLAN_NAMES[plan], self._day(grace_until)
        return self._send_billing(
            to, "Não conseguimos cobrar sua assinatura do CriptEnv / We could not charge your CriptEnv subscription",
            [f"A cobrança do plano {name} não foi aprovada.",
             f"Seu plano continua valendo até {day}. Sem pagamento até lá, a conta volta ao Free.",
             "Nada é apagado: seus segredos continuam acessíveis em qualquer plano."],
            [f"The charge for the {name} plan was not approved.",
             f"Your plan holds until {day}. Without a payment by then, the account goes back to Free.",
             "Nothing is deleted: your secrets stay accessible on any plan."],
        )

    def send_back_to_free(self, to: str, *, plan: str) -> Optional[dict]:
        name = self._PLAN_NAMES[plan]
        return self._send_billing(
            to, "Sua conta do CriptEnv voltou ao Free / Your CriptEnv account is back on Free",
            [f"O plano {name} terminou e a conta voltou ao Free.",
             "Nada foi apagado. O que passa dos limites do Free continua lá; só não dá para criar mais."],
            [f"The {name} plan ended and the account is back on Free.",
             "Nothing was deleted. What exceeds the Free limits is still there; you just cannot create more."],
        )

    def send_subscription_canceled(
        self, to: str, *, plan: str, ends_at: Optional[datetime], refunded: bool,
    ) -> Optional[dict]:
        name = self._PLAN_NAMES[plan]
        if refunded:
            pt = "O valor pago foi devolvido e a conta voltou ao Free."
            en = "The amount paid was refunded and the account is back on Free."
        else:
            pt = f"O plano continua valendo até {self._day(ends_at)}; depois a conta volta ao Free."
            en = f"The plan holds until {self._day(ends_at)}; then the account goes back to Free."
        return self._send_billing(
            to, f"Assinatura do CriptEnv {name} cancelada / CriptEnv {name} subscription canceled",
            [f"Sua assinatura do plano {name} foi cancelada. Não haverá novas cobranças.", pt],
            [f"Your {name} subscription was canceled. There will be no further charges.", en],
        )

    def send_billing_admin(self, subject: str, lines: list[str]) -> Optional[dict]:
        """To whoever runs billing: invoice data of a payment, or a refund that needs a human."""
        to = settings.BILLING_NOTIFY_EMAIL
        if not to:
            logger.warning("Billing notice with no BILLING_NOTIFY_EMAIL: %s | %s", subject, " | ".join(lines))
            return None
        subject = f"[CriptEnv cobrança] {subject}"
        # The lines carry what users typed (name, address): escaped, so they cannot plant a link in this e-mail.
        content = "".join(
            f'<p style="margin:0 0 8px;font-size:14px;color:#374151;">{escape(line)}</p>' for line in lines
        )
        return self._send(to, subject, self._base_template(title=subject, content_html=content), "\n".join(lines))

    # ─── Email: Project Invite ────────────────────────────────────────────────

    def send_project_transferred(
        self, to: str, *, project_name: str, new_owner: str, previous_owner: str
    ) -> Optional[dict]:
        # One line each: a name with line breaks could pass for a paragraph of this e-mail.
        project_name, new_owner, previous_owner = (" ".join(name.split()) for name in (project_name, new_owner, previous_owner))
        return self._send_bilingual(
            to, "Um projeto do CriptEnv mudou de dono / A CriptEnv project has a new owner",
            [f"O projeto {project_name} passou de {previous_owner} para {new_owner}.",
             f"Os limites e recursos do projeto seguem agora o plano de {new_owner}. {previous_owner} continua como administrador.",
             "Se você não esperava essa mudança, escreva para support@criptenv.dev."],
            [f"The project {project_name} went from {previous_owner} to {new_owner}.",
             f"Its limits and features now follow {new_owner}'s plan. {previous_owner} stays as an admin.",
             "If you did not expect this change, write to support@criptenv.dev."],
            "/projects", "Projetos / Projects",
        )

    def send_project_invite(
        self,
        to: str,
        invite_url: str,
        project_name: str,
        role: str,
        invited_by_name: str = "",
        expires_days: int = 7
    ) -> Optional[dict]:
        """Send a project invitation email. Anyone can invite any address, so what they typed is never markup or a link."""
        subject_name = _one_line(project_name)
        project_name, invited_by_name = _unlinked(subject_name), _unlinked(_one_line(invited_by_name))
        project_html = escape(project_name)
        inviter_text = f" <strong style=\"color:#111827;\">{escape(invited_by_name)}</strong> has invited you" if invited_by_name else " You've been invited"

        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Project Invitation</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          {inviter_text} to join the project <strong style="color:#111827;">{project_html}</strong> on CriptEnv
          with <strong style="color:#111827;">{role}</strong> access.
        </p>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          CriptEnv is a zero-knowledge secret management platform. By accepting this invitation,
          you'll be able to securely manage environment variables, API keys, and sensitive credentials
          alongside your team — with full client-side encryption ensuring your secrets never leave
          your device unencrypted.
        </p>
        {self._cta_button(invite_url, "Accept Invitation")}
        <p style="margin:0 0 8px;font-size:13px;color:#6b7280;">
          Or copy and paste this link into your browser:
        </p>
        {self._url_box(invite_url)}
        <p style="margin:16px 0 0;font-size:13px;color:#6b7280;">
          This invitation expires in <strong style="color:#374151;">{expires_days} days</strong>.
        </p>
        {self._security_box("If you were not expecting this invitation, you can safely ignore this email. No access will be granted unless you explicitly accept the invitation.")}
        """

        html = self._base_template(
            title=f"Invitation to join {project_html} — CriptEnv",
            content_html=content,
            preheader=f"You've been invited to join {project_html} on CriptEnv."
        )

        text = f"""Project Invitation — CriptEnv

{invited_by_name + " has invited you" if invited_by_name else "You've been invited"} to join the project "{project_name}" on CriptEnv with {role} access.

CriptEnv is a zero-knowledge secret management platform. By accepting this invitation, you'll be able to securely manage environment variables, API keys, and sensitive credentials alongside your team — with full client-side encryption ensuring your secrets never leave your device unencrypted.

Use the link below to accept the invitation:
{invite_url}

This invitation expires in {expires_days} days.

SECURITY NOTICE: If you were not expecting this invitation, you can safely ignore this email. No access will be granted unless you explicitly accept the invitation.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, f"Invitation to join {subject_name} on CriptEnv", html, text)

    # ─── Email: Email Changed ─────────────────────────────────────────────────

    def send_email_changed(self, to: str, old_email: str) -> Optional[dict]:
        """Notify user that their account email address was changed."""
        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Email Address Updated</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          The email address for your CriptEnv account has been successfully updated.
        </p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:16px 0;background-color:#f9fafb;border-radius:8px;border:1px solid #e5e7eb;">
          <tr>
            <td style="padding:20px 24px;">
              <p style="margin:0 0 8px;font-size:13px;color:#9ca3af;text-transform:uppercase;letter-spacing:0.5px;">Previous Email</p>
              <p style="margin:0;font-size:15px;color:#ef4444;font-weight:500;">{old_email}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:0 24px 20px;">
              <p style="margin:0 0 8px;font-size:13px;color:#9ca3af;text-transform:uppercase;letter-spacing:0.5px;">New Email</p>
              <p style="margin:0;font-size:15px;color:#10b981;font-weight:500;">{to}</p>
            </td>
          </tr>
        </table>
        <p style="margin:16px 0 0;font-size:15px;color:#374151;line-height:1.6;">
          All future notifications, security alerts, and account-related communications will be sent to this new address.
        </p>
        {self._security_box("If you did not make this change, your account may have been compromised. Please change your password immediately and enable Two-Factor Authentication if you haven't already. Contact our support team for further assistance.")}
        """

        html = self._base_template(
            title="Email Updated — CriptEnv",
            content_html=content,
            preheader="Your CriptEnv account email address has been updated."
        )

        text = f"""Email Address Updated — CriptEnv

The email address for your CriptEnv account has been successfully updated.

Previous Email: {old_email}
New Email: {to}

All future notifications, security alerts, and account-related communications will be sent to this new address.

SECURITY NOTICE: If you did not make this change, your account may have been compromised. Please change your password immediately and enable Two-Factor Authentication if you haven't already. Contact our support team for further assistance.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Your CriptEnv email address has been updated", html, text)

    # ─── Email: Email Changed Alert (to old address) ──────────────────────────

    def send_email_changed_alert_to_old(self, to: str, new_email: str) -> Optional[dict]:
        """Send a security alert to the old email address when email is changed."""
        content = f"""
        <h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#111827;">Security Alert: Email Address Changed</h1>
        <p style="margin:0 0 16px;font-size:15px;color:#374151;line-height:1.6;">
          The email address associated with your CriptEnv account has been changed.
        </p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:16px 0;background-color:#f9fafb;border-radius:8px;border:1px solid #e5e7eb;">
          <tr>
            <td style="padding:20px 24px;">
              <p style="margin:0 0 8px;font-size:13px;color:#9ca3af;text-transform:uppercase;letter-spacing:0.5px;">New Email Address</p>
              <p style="margin:0;font-size:15px;color:#111827;font-weight:500;">{new_email}</p>
            </td>
          </tr>
        </table>
        <p style="margin:16px 0 0;font-size:15px;color:#374151;line-height:1.6;">
          If you made this change, no further action is needed. All future communications will be sent to the new address.
        </p>
        {self._security_box("If you did NOT make this change, your account security may be at risk. Please contact our support team immediately to secure your account. We strongly recommend reviewing your recent account activity and enabling Two-Factor Authentication if you haven't already.")}
        <p style="margin:24px 0 0;font-size:14px;color:#6b7280;line-height:1.6;border-top:1px solid #e5e7eb;padding-top:16px;">
          <strong style="color:#374151;">Why am I receiving this?</strong><br>
          This is a standard security notification sent to your previous email address whenever your account email is updated. It ensures you are aware of critical changes to your account.
        </p>
        """

        html = self._base_template(
            title="Security Alert: Email Changed — CriptEnv",
            content_html=content,
            preheader="Your CriptEnv account email address has been changed."
        )

        text = f"""Security Alert: Email Address Changed — CriptEnv

The email address associated with your CriptEnv account has been changed.

New Email Address: {new_email}

If you made this change, no further action is needed. All future communications will be sent to the new address.

SECURITY NOTICE: If you did NOT make this change, your account security may be at risk. Please contact our support team immediately to secure your account. We strongly recommend reviewing your recent account activity and enabling Two-Factor Authentication if you haven't already.

—
Why am I receiving this?
This is a standard security notification sent to your previous email address whenever your account email is updated. It ensures you are aware of critical changes to your account.

—
CriptEnv — Zero-Knowledge Secret Management
Need help? Visit {settings.FRONTEND_URL}/support
"""
        return self._send(to, "Security Alert: Your CriptEnv email has been changed", html, text)
