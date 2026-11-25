"""Targeted unit tests for NDJSON streaming in redaction_stream_controller."""

import json

from fastapi.testclient import TestClient
from src.controller import redaction_controller, redaction_stream_controller
from src.main import app


def _auth_headers(client: TestClient) -> dict[str, str]:
    """Authenticate as the seeded test admin and return X-Auth-Token headers."""
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@anonymia.ensai.fr", "password": "Anonymia!Admin2026#Secure"},
    )
    assert login_res.status_code == 200
    return {"X-Auth-Token": login_res.json()["access_token"]}


def _parse_ndjson(raw_text: str) -> list[dict]:
    """Parse an NDJSON response body into a list of event dictionaries."""
    return [json.loads(line) for line in raw_text.splitlines() if line.strip()]


def test_stream_whitespace_returns_complete_event():
    """POST /api/v1/sanitize/stream returns a single complete event for whitespace-only input."""
    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize/stream",
        headers=headers,
        json={"text": "   \n  ", "detection_method": "regex", "redaction_strategy": "masking"},
    )
    assert res.status_code == 200
    events = _parse_ndjson(res.text)
    assert len(events) == 1
    assert events[0]["event"] == "complete"
    assert events[0]["data"]["pii_detectees"] == []


def test_stream_regex_emits_all_steps():
    """POST /api/v1/sanitize/stream in regex mode emits prefilter, judge, detection, validation, and complete."""
    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize/stream",
        headers=headers,
        json={
            "text": "Contactez jean.dupont@ensai.fr ou 06 12 34 56 78.",
            "detection_method": "regex",
            "redaction_strategy": "masking",
            "enable_llm_judge": False,
        },
    )
    assert res.status_code == 200
    events = _parse_ndjson(res.text)
    event_names = [e["event"] for e in events]
    assert event_names == [
        "step1_prefilter",
        "step_judge",
        "step_detection",
        "step_validation",
        "complete",
    ]
    assert events[1]["status"] == "non_sollicite"
    complete_data = events[-1]["data"]
    assert "[EMAIL_1]" in complete_data["txt_caviarde"]
    assert complete_data["mode_degrade"] is False


def test_stream_standard_timeout_triggers_regex_fallback(monkeypatch):
    """POST /api/v1/sanitize/stream falls back to regex in degraded mode when detect_async times out."""

    async def _timeout_detect(*args, **kwargs):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr(redaction_controller.detection_service, "detect_async", _timeout_detect)

    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize/stream",
        headers=headers,
        json={
            "text": "Email: alice@ensai.fr",
            "detection_method": "hybrid",
            "redaction_strategy": "masking",
            "enable_llm_judge": False,
        },
    )
    assert res.status_code == 200
    events = _parse_ndjson(res.text)
    det_event = next(e for e in events if e["event"] == "step_detection")
    assert det_event["is_degraded"] is True
    complete_data = events[-1]["data"]
    assert complete_data["mode_degrade"] is True
    assert "[EMAIL_1]" in complete_data["txt_caviarde"]


def test_stream_standard_runtime_error_triggers_regex_fallback(monkeypatch):
    """POST /api/v1/sanitize/stream falls back to regex in degraded mode on unexpected inference error."""

    async def _boom_detect(*args, **kwargs):
        raise RuntimeError("inference crashed")

    monkeypatch.setattr(redaction_controller.detection_service, "detect_async", _boom_detect)

    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize/stream",
        headers=headers,
        json={
            "text": "Email: bob@ensai.fr",
            "detection_method": "hybrid",
            "redaction_strategy": "masking",
            "enable_llm_judge": False,
        },
    )
    assert res.status_code == 200
    events = _parse_ndjson(res.text)
    det_event = next(e for e in events if e["event"] == "step_detection")
    assert det_event["is_degraded"] is True
    assert "inference crashed" in det_event["degraded_reason"]


def test_stream_llm_direct_emits_expected_events(monkeypatch):
    """POST /api/v1/sanitize/stream in llm_direct mode streams judge, detection, validation, and complete."""

    async def _fake_direct(*args, **kwargs):
        return (
            "Bonjour [NOM_1]",
            "Bonjour [NOM_1]",
            "Bonjour Michel",
            ["LlmDirectRedactor"],
            False,
            None,
        )

    class _FakeJudge:
        def __init__(self, client=None):
            self.client = client

        def evaluate(self, text: str) -> dict:
            return {"est_suspect": False, "confiance": 0.99, "motif": "RAS", "statut": "Sain"}

    monkeypatch.setattr(redaction_stream_controller, "execute_llm_direct_redaction", _fake_direct)
    monkeypatch.setattr(redaction_stream_controller, "LlmJudge", _FakeJudge)
    monkeypatch.setattr(
        redaction_controller.detection_service, "resolve_llm_client", lambda uid: object()
    )

    client = TestClient(app)
    headers = _auth_headers(client)
    res = client.post(
        "/api/v1/sanitize/stream",
        headers=headers,
        json={
            "text": "Bonjour Jean",
            "detection_method": "llm_direct",
            "redaction_strategy": "masking",
            "enable_llm_judge": True,
        },
    )
    assert res.status_code == 200
    events = _parse_ndjson(res.text)
    event_names = [e["event"] for e in events]
    assert "step1_prefilter" in event_names
    assert "step_judge" in event_names
    assert "step_detection" in event_names
    assert "step_validation" in event_names
    assert event_names[-1] == "complete"
    assert events[-1]["data"]["txt_caviarde"] == "Bonjour [NOM_1]"
