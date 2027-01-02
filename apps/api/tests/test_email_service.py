"""Tests for transactional email markup."""

from decimal import Decimal

import pytest

from app.services.email_service import EmailService

TYPED = "<a href='https://evil.example'>Acesse</a>\n\nSua conta foi bloqueada: entre em www.evil.example agora " + "x" * 200


def test_cta_button_uses_mobile_safe_centered_table_markup():
    html = EmailService._cta_button("https://example.com/invite", "Accept Invitation")

    assert 'width="100%"' in html
    assert 'align="center"' in html
    assert "box-sizing:border-box" in html
    assert 'class="btn"' not in html
    assert "max-width:280px" in html


@pytest.mark.parametrize("send", [
    lambda mail: mail.send_project_invite("bia@example.com", "https://criptenv.dev/invites/accept?token=t", TYPED, "admin", TYPED),
    lambda mail: mail.send_project_invite("bia@example.com", "https://criptenv.dev/invites/accept?token=t", "www.evil.example", "admin", ""),
    lambda mail: mail.send_project_transferred("bia@example.com", project_name=TYPED, new_owner=TYPED, previous_owner=TYPED),
    lambda mail: mail.send_welcome("bia@example.com", TYPED),
    lambda mail: mail.send_contribution_thank_you("bia@example.com", Decimal("10"), TYPED),
])
def test_what_somebody_typed_is_never_markup_or_a_link(monkeypatch, send):
    out = []
    monkeypatch.setattr(EmailService, "_send", lambda self, to, subject, html, text=None: out.append((subject, html, text)))
    send(EmailService())
    (subject, html, text), = out
    assert "<a href='" not in html
    # Mail apps link a bare address on their own, in both versions of the message.
    assert "evil.example" not in html + text
    assert "\n" not in subject and len(subject) < 120
    assert "x" * 20 not in html + text


def test_an_ordinary_name_reaches_the_invite_as_it_is(monkeypatch):
    out = []
    monkeypatch.setattr(EmailService, "_send", lambda self, to, subject, html, text=None: out.append((subject, html, text)))
    EmailService().send_project_invite("bia@example.com", "https://criptenv.dev/invites/accept?token=t", "Loja & Cia", "admin", "Ana D'Ávila")
    (subject, html, text), = out
    assert subject == "Invitation to join Loja & Cia on CriptEnv"
    assert "Loja &amp; Cia" in html and "Ana D&#x27;Ávila" in html
    assert 'project "Loja & Cia"' in text and "Ana D'Ávila has invited you" in text
    assert 'href="https://criptenv.dev/invites/accept?token=t"' in html
