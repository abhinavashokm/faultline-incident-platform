import html
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from string import Template

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    """Rendered email subject with plain-text and HTML bodies."""

    subject: str
    text_body: str
    html_body: str


@lru_cache(maxsize=16)
def _load_template_file(filename: str) -> Template:
    content = (_TEMPLATES_DIR / filename).read_text(encoding="utf-8")
    return Template(content)


def render_email_template(
    template_name: str,
    *,
    subject: str,
    title: str,
    preheader: str,
    context: Mapping[str, object],
) -> RenderedEmail:
    """Render a named email template into plain-text and HTML bodies."""
    raw_ctx = {key: str(value) for key, value in context.items()}
    escaped_ctx = {key: html.escape(val, quote=True) for key, val in raw_ctx.items()}

    text_body = _load_template_file(f"{template_name}.txt").substitute(raw_ctx)
    inner_html = _load_template_file(f"{template_name}.html").substitute(escaped_ctx)
    html_body = _load_template_file("base.html").substitute(
        {
            "title": html.escape(title, quote=True),
            "preheader": html.escape(preheader, quote=True),
            "body": inner_html,
        }
    )

    return RenderedEmail(
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )


def render_verification_code_email(code: str, expires_in_minutes: int) -> RenderedEmail:
    """Render the OTP verification email."""
    return render_email_template(
        "otp_verification",
        subject="Verify your email address - Faultline",
        title="Verify your email address",
        preheader=f"Your Faultline verification code expires in {expires_in_minutes} minutes.",
        context={
            "code": code,
            "expires_in_minutes": expires_in_minutes,
        },
    )
