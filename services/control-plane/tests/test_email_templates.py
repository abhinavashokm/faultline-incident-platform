from app.core.integrations.email_templates import render_verification_code_email


def test_render_verification_code_email_contains_code_and_expiry() -> None:
    rendered = render_verification_code_email(code="849201", expires_in_minutes=15)

    assert rendered.subject == "Verify your email address - Faultline"
    assert "849201" in rendered.text_body
    assert "15 minutes" in rendered.text_body
    assert "849201" in rendered.html_body
    assert "15 minutes" in rendered.html_body
    assert "<!DOCTYPE html>" in rendered.html_body
    assert "Faultline" in rendered.html_body


def test_render_verification_code_email_escapes_html() -> None:
    rendered = render_verification_code_email(
        code="<script>alert(1)</script>", expires_in_minutes=10
    )

    assert "<script>" not in rendered.html_body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered.html_body
