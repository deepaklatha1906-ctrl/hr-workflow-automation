"""PII masking unit tests used by logs and audit details."""

from __future__ import annotations

from app.core.masking import mask_mapping, mask_pii


def test_mask_email_phone_aadhaar_and_pan() -> None:
    email = mask_pii("person@example.com")
    assert email == "p***@example.com"

    phone = mask_pii("+91-90000-12345")
    assert phone.endswith("2345")
    assert "+91-90000-12345" not in phone

    aadhaar = mask_pii("1234 5678 9012")
    assert aadhaar == "XXXX XXXX 9012"

    pan = mask_pii("ABCDE1234F")
    assert pan == "ABCDE****F"


def test_mask_mapping_recurses_into_nested_lists_and_dicts() -> None:
    masked = mask_mapping(
        {
            "candidate": {
                "email": "person@example.com",
                "contacts": [
                    "+91-90000-12345",
                    {"backup_email": "backup@example.com"},
                ],
            }
        }
    )

    assert masked["candidate"]["email"] == "p***@example.com"
    assert masked["candidate"]["contacts"][0] != "+91-90000-12345"
    assert masked["candidate"]["contacts"][1]["backup_email"] == "b***@example.com"
