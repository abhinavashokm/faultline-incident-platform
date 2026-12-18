from app.delivery.email_templates import (
    render_channel_created_email,
    render_issue_alert_email,
    render_test_notification_email,
)


def test_render_channel_created_email() -> None:
    rendered = render_channel_created_email(
        channel_name="<script>alert('xss')</script>\r\nOn-Call",
        project_id="proj-123",
        enabled=True,
        created_by="user-456",
        created_at_utc="2026-12-18T10:00:00Z",
    )

    assert "\r" not in rendered.subject
    assert "\n" not in rendered.subject
    assert "Status: Enabled" in rendered.text_body
    assert "proj-123" in rendered.text_body
    assert "user-456" in rendered.text_body
    assert "<script>" not in rendered.html_body
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in rendered.html_body
    assert "<!DOCTYPE html>" in rendered.html_body


def test_render_test_notification_email() -> None:
    rendered = render_test_notification_email(
        channel_name="Ops Email",
        destination="ops@faultline.io",
    )

    assert rendered.subject == "[Faultline] Test notification"
    assert "Ops Email" in rendered.text_body
    assert "ops@faultline.io" in rendered.text_body
    assert "Project ID" not in rendered.text_body
    assert "Ops Email" in rendered.html_body
    assert "Project ID" not in rendered.html_body
    assert "<!DOCTYPE html>" in rendered.html_body


def test_render_issue_alert_email_with_and_without_link() -> None:
    with_link = render_issue_alert_email(
        project_id="proj-123",
        title="ZeroDivisionError: <boom>",
        level="error",
        environment="production",
        release="v1.2.3",
        first_seen="2026-12-18T15:30:00+05:30",
        issue_link="https://app.faultline.io/issues/iss-1",
    )

    assert with_link.subject == "[Faultline] New issue in proj-123: ZeroDivisionError: <boom>"
    assert "View Issue: https://app.faultline.io/issues/iss-1" in with_link.text_body
    assert "Dec 18, 2026, 15:30:00 UTC+05:30" in with_link.text_body
    assert "View in Faultline" in with_link.html_body
    assert "Dec 18, 2026, 15:30:00 UTC+05:30" in with_link.html_body
    assert "ZeroDivisionError: &lt;boom&gt;" in with_link.html_body

    without_link = render_issue_alert_email(
        project_id="proj-123",
        title="TimeoutError",
        level="warning",
        environment="staging",
        release="none",
        first_seen="N/A",
    )

    assert "View Issue:" not in without_link.text_body
    assert "View in Faultline" not in without_link.html_body
    assert "N/A" in without_link.text_body
