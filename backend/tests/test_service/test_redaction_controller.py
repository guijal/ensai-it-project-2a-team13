"""Targeted controller tests for redaction_controller edge cases and error branches."""

from fastapi.testclient import TestClient
from src.main import app


def _auth_headers(client: TestClient) -> dict[str, str]:
    """Authenticate as the seeded test admin and return X-Auth-Token headers."""
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@anonymia.ensai.fr", "password": "Anonymia!Admin2026#Secure"},
    )
    assert login_res.status_code == 200
    return {"X-Auth-Token": login_res.json()["access_token"]}


def test_sanitize_regex_masks_pii_and_can_hide_cleartext():
    """POST /api/v1/sanitize in regex mode masks PII and respects include_cleartext_pii=False."""
    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize",
        headers=headers,
        json={
            "text": "Contactez jean.dupont@ensai.fr ou 06 12 34 56 78.",
            "detection_method": "regex",
            "redaction_strategy": "masking",
            "include_cleartext_pii": False,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert "[EMAIL_1]" in body["txt_caviarde"]
    assert body["mode_degrade"] is False
    assert all(
        "jean.dupont" not in ent["valeur"] and "06 12" not in ent["valeur"]
        for ent in body["pii_detectees"]
    )


def test_sanitize_empty_or_whitespace_returns_400_or_422():
    """POST /api/v1/sanitize handles whitespace-only documents with 0 PII and rejects empty text."""
    client = TestClient(app)
    headers = _auth_headers(client)
    res_ws = client.post(
        "/api/v1/sanitize",
        headers=headers,
        json={"text": "   \n  ", "detection_method": "regex", "redaction_strategy": "masking"},
    )
    assert res_ws.status_code == 200
    assert res_ws.json()["pii_detectees"] == []

    res_empty = client.post(
        "/api/v1/sanitize",
        headers=headers,
        json={"text": "", "detection_method": "regex", "redaction_strategy": "masking"},
    )
    assert res_empty.status_code in (400, 422)


def test_sanitize_invalid_method_returns_422():
    """POST /api/v1/sanitize rejects unsupported detection methods."""
    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize",
        headers=headers,
        json={
            "text": "Bonjour",
            "detection_method": "unknown_method",
            "redaction_strategy": "masking",
        },
    )
    assert res.status_code == 422
