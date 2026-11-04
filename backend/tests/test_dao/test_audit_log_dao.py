from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from src.business_object.audit_log import AuditLog
from src.dao.audit_log_dao import AuditLogDao


def test_audit_log_dao_insert():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {
        "id_audit": 101,
        "date_traitement": datetime(2026, 4, 1, 10, 0, 0),
    }
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.audit_log_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = AuditLogDao()
        log_entry = AuditLog(
            doc_hash="abc123hash",
            statut="Succes",
            nb_pii=3,
            types_pii="EMAIL (1), TEL (2)",
            detecteurs="RegexDetector",
            nom_fichier="doc.txt",
        )
        saved = dao.insert(log_entry)

        assert saved.id_audit == 101
        assert saved.date_traitement is not None


def test_audit_log_dao_list_all():
    mock_rows = [
        {
            "id_audit": 1,
            "date_traitement": datetime(2026, 4, 1, 14, 30, 0),
            "email_utilisateur": "admin@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash1",
            "nom_fichier": "test.txt",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (1), NOM (1)",
            "detecteurs": "RegexDetector, LlmDetector",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 120,
        }
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = mock_rows
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.audit_log_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = AuditLogDao()
        logs = dao.list_all(limit=10)

        assert len(logs) == 1
        assert logs[0]["id_audit"] == 1
        assert logs[0]["email_utilisateur"] == "admin@ensai.fr"
        assert logs[0]["nb_pii"] == 2
        assert "2026-04-01" in logs[0]["date_traitement"].isoformat()
        assert logs[0]["nom_fichier"] == ".txt"


def test_audit_log_dao_exceptions():
    mock_conn = MagicMock()
    mock_conn.cursor.side_effect = RuntimeError("DB connection failure")

    with patch("src.dao.audit_log_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = AuditLogDao()

        with pytest.raises(RuntimeError):
            dao.insert(AuditLog(doc_hash="hash"))
        with pytest.raises(RuntimeError):
            dao.list_all()
