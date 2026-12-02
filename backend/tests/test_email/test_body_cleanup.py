from __future__ import annotations

from emailing.body_cleanup import (
    clean_email_body,
    find_placeholders,
    has_placeholder,
)


def test_find_placeholders_detects_common_ones():
    body = "Best regards,\n[Your Name]\n[Your Title]\n[Phone Number]\n[Email Address]"
    found = find_placeholders(body)
    assert "[Your Name]" in found
    assert "[Phone Number]" in found
    assert len(found) == 4


def test_find_placeholders_is_case_insensitive():
    assert find_placeholders("[your name]") == ["[your name]"]
    assert find_placeholders("[YOUR PHONE]") == ["[YOUR PHONE]"]


def test_find_placeholders_ignores_normal_bracketed_text():
    assert find_placeholders("Our MOQ [50 units] and lead time [2 weeks]") == []
    assert not has_placeholder("Our MOQ [50 units]")


def test_clean_removes_unfillable_signature_lines():
    body = (
        "Dear team,\n\nWe supply wholesale units.\n\n"
        "Best regards,\n[Your Name]\n[Your Title]\nHealcity\n"
        "[Phone Number]\n[Email Address]"
    )
    cleaned, removed = clean_email_body(body)
    assert "[Your Name]" not in cleaned
    assert "[Your Title]" not in cleaned
    assert "[Phone Number]" not in cleaned
    assert "[Email Address]" not in cleaned
    # The brand line is real content and must survive.
    assert "Healcity" in cleaned
    assert "Best regards," in cleaned
    assert not has_placeholder(cleaned)
    assert len(removed) == 4


def test_clean_keeps_body_content():
    body = (
        "Dear Discount Spa Equipment team,\n\n"
        "I noticed your company specializes in wellness equipment.\n\n"
        "Best regards,\n[Your Name]\nHealcity"
    )
    cleaned, _ = clean_email_body(body)
    assert "Dear Discount Spa Equipment team," in cleaned
    assert "I noticed your company specializes in wellness equipment." in cleaned


def test_clean_drops_placeholder_inside_body_text():
    body = "Dear team,\n\nSend pricing to [Your Email].\n\nBest regards,\nSomwyn"
    cleaned, removed = clean_email_body(body)
    assert "[Your Email]" not in cleaned
    # The sentence that carried it is gone rather than half-filled.
    assert "Send pricing to" not in cleaned
    assert "Best regards," in cleaned
    assert "Somwyn" in cleaned
    assert removed == ["[Your Email]"]


def test_clean_handles_single_line_signature():
    body = "Hello,\n\nWe supply units.\n\nBest regards,\n[Your Name] | [Title] | Healcity | [Phone] | [Email]"
    cleaned, removed = clean_email_body(body)
    assert not has_placeholder(cleaned)
    assert "Hello," in cleaned
    assert "We supply units." in cleaned
    assert len(removed) == 4


def test_clean_handles_labeled_signature_lines():
    body = (
        "Hello,\n\nWe supply units.\n\n"
        "Best regards,\n[Your Name]\nProduct Sourcing Specialist\n"
        "Healcity Wholesale Division\nEmail: [Your Email]\nPhone: [Your Phone]"
    )
    cleaned, _ = clean_email_body(body)
    assert not has_placeholder(cleaned)
    assert "Product Sourcing Specialist" in cleaned
    assert "Healcity Wholesale Division" in cleaned


def test_clean_leaves_clean_body_untouched():
    body = "Dear team,\n\nWe supply units.\n\nBest regards,\nSomwyn Team"
    cleaned, removed = clean_email_body(body)
    assert cleaned == body
    assert removed == []


def test_clean_handles_empty_body():
    cleaned, removed = clean_email_body("")
    assert cleaned == ""
    assert removed == []
