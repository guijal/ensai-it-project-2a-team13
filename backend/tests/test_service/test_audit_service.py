from unittest.mock import MagicMock

from src.service.audit_service import AuditService


def test_audit_service_record_success():
    mock_dao = MagicMock()

    def fake_insert(entry):
        entry.id_audit = 50
        return entry

    mock_dao.insert.side_effect = fake_insert

    service = AuditService(audit_log_dao=mock_dao)
    entry = service.record(
        doc_hash="sha256sample",
        statut="Succes",
        nb_pii=4,
        types_pii="EMAIL, TEL",
        detecteurs="RegexDetector",
    )

    assert entry is not None
    assert entry.id_audit == 50
    assert entry.doc_hash == "sha256sample"
    assert entry.nb_pii == 4


def test_audit_service_record_handles_exception():
    mock_dao = MagicMock()
    mock_dao.insert.side_effect = RuntimeError("DB connection error")

    service = AuditService(audit_log_dao=mock_dao)
    entry = service.record(doc_hash="sha256sample")

    assert entry is None


def test_audit_service_get_logs():
    mock_dao = MagicMock()
    mock_dao.list_all.return_value = [
        {"id": 1, "doc_hash": "hash1", "statut": "Succes"}
    ]

    service = AuditService(audit_log_dao=mock_dao)
    logs = service.get_logs()

    assert len(logs) == 1
    assert logs[0]["id"] == 1


def test_audit_service_get_logs_handles_exception():
    mock_dao = MagicMock()
    mock_dao.list_all.side_effect = RuntimeError("DB connection error")

    service = AuditService(audit_log_dao=mock_dao)
    logs = service.get_logs()

    assert logs == []
