import html
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from string import Template

from app.delivery.email import strip_crlf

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
    accent_color: str = "#2563eb",
    context: Mapping[str, object],
    raw_html_context: Mapping[str, str] | None = None,
    raw_text_context: Mapping[str, str] | None = None,
) -> RenderedEmail:
    """Render a named email template into plain-text and HTML bodies."""
    raw_ctx = {key: str(value) for key, value in context.items()}
    escaped_ctx = {key: html.escape(val, quote=True) for key, val in raw_ctx.items()}

    if raw_text_context:
        raw_ctx.update(raw_text_context)
    if raw_html_context:
        escaped_ctx.update(raw_html_context)

    text_body = _load_template_file(f"{template_name}.txt").substitute(raw_ctx)
    inner_html = _load_template_file(f"{template_name}.html").substitute(escaped_ctx)
    html_body = _load_template_file("base.html").substitute(
        {
            "title": html.escape(title, quote=True),
            "preheader": html.escape(preheader, quote=True),
            "accent_color": html.escape(accent_color, quote=True),
            "body": inner_html,
        }
    )

    return RenderedEmail(
        subject=strip_crlf(subject),
        text_body=text_body,
        html_body=html_body,
    )


def render_channel_created_email(
    *,
    channel_name: str,
    project_id: str,
    enabled: bool,
    created_by: str,
    created_at_utc: str,
) -> RenderedEmail:
    """Render the notification channel creation confirmation email."""
    clean_name = strip_crlf(channel_name)
    status_text = "Enabled" if enabled else "Disabled"
    return render_email_template(
        "channel_created",
        subject=f'Your Faultline notification channel "{clean_name}" was added',
        title="Faultline Notification Channel Added",
        preheader=f'Notification channel "{clean_name}" ({status_text}) was added.',
        accent_color="#2563eb",
        context={
            "channel_name": clean_name,
            "project_id": project_id,
            "status_text": status_text,
            "created_by": created_by,
            "created_at_utc": created_at_utc,
        },
    )


def render_test_notification_email(
    *,
    channel_name: str,
    destination: str,
) -> RenderedEmail:
    """Render the test notification email for an email channel."""
    clean_name = strip_crlf(channel_name)
    return render_email_template(
        "test_notification",
        subject="[Faultline] Test notification",
        title="Test Notification",
        preheader="This is a test notification from Faultline.",
        accent_color="#2563eb",
        context={
            "channel_name": clean_name,
            "destination": destination,
        },
    )


def _format_timestamp(value: str) -> str:
    """Format an ISO-8601 timestamp into a human-readable timezone-aware string."""
    stripped = value.strip()
    if not stripped:
        return value
    try:
        dt = datetime.fromisoformat(stripped)
    except ValueError:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    tz_label = dt.tzname() or dt.strftime("%z")
    return f"{dt.strftime('%b %d, %Y, %H:%M:%S')} {tz_label}"


def render_issue_alert_email(
    *,
    project_id: str,
    title: str,
    level: str,
    environment: str,
    release: str,
    first_seen: str,
    issue_link: str = "",
) -> RenderedEmail:
    """Render the new-issue alert email."""
    formatted_first_seen = _format_timestamp(first_seen)
    cta_text = f"\n\nView Issue: {issue_link}" if issue_link else ""
    cta_html = (
        f'<p style="margin:0;"><a href="{html.escape(issue_link, quote=True)}" '
        'style="display:inline-block;padding:10px 18px;background-color:#2563eb;'
        "color:#ffffff;font-size:14px;font-weight:600;text-decoration:none;"
        'border-radius:6px;">View in Faultline</a></p>'
        if issue_link
        else ""
    )

    return render_email_template(
        "issue_alert",
        subject=f"[Faultline] New issue in {project_id}: {title}",
        title=f"New issue in {project_id}",
        preheader=f"[{level}] {title}",
        accent_color="#dc2626",
        context={
            "project_id": project_id,
            "title": title,
            "level": level,
            "environment": environment,
            "release": release,
            "first_seen": formatted_first_seen,
        },
        raw_text_context={"cta_text": cta_text},
        raw_html_context={"cta_html": cta_html},
    )
