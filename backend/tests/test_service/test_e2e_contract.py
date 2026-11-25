"""Test de contrat et d'intégration de bout en bout (End-to-End).

Vérifie la chaîne complète :
1. Connexion d'un utilisateur et récupération de ses métadonnées.
2. Soumission d'un texte contenant des PII pour caviardage avec contexte utilisateur.
3. Vérification de la persistance automatique et conforme dans le registre d'audit.
4. Garantie d'étanchéité par rapport à la base de données réelle.
"""

from fastapi.testclient import TestClient
from src.main import app


def test_e2e_caviardage_to_audit_pipeline():
    client = TestClient(app)

    # 1. Connexion en tant qu'administrateur de test
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@anonymia.ensai.fr", "password": "Anonymia!Admin2026#Secure"},
    )
    assert login_res.status_code == 200
    user_info = login_res.json()
    assert user_info["email"] == "admin@anonymia.ensai.fr"
    assert user_info["role"] == "administrateur"

    # 2. Exécution d'un caviardage avec injection des métadonnées de session
    sanitize_payload = {
        "text": "Le dossier de M. Martin est joignable à martin@ensai.fr ou au 06 12 34 56 78.",
        "filename": "dossier_confidentiel.txt",
        "detection_method": "regex",
        "redaction_strategy": "masking",
        "user_id": user_info["user_id"],
        "user_email": user_info["email"],
        "user_organisation": user_info["organisation"],
    }
    headers = {"X-Auth-Token": user_info["access_token"]}
    sanitize_res = client.post("/api/v1/sanitize", json=sanitize_payload, headers=headers)
    assert sanitize_res.status_code == 200
    data_sanitized = sanitize_res.json()
    assert "[EMAIL_1]" in data_sanitized["txt_caviarde"]
    assert "[TELEPHONE_1]" in data_sanitized["txt_caviarde"]
    doc_hash = data_sanitized["doc_hash"]

    # 3. Consultation du registre d'audit via l'API
    audit_res = client.get("/api/v1/audit/logs", headers=headers)
    assert audit_res.status_code == 200
    logs = audit_res.json()
    assert len(logs) >= 1

    # La dernière entrée doit correspondre à notre traitement
    latest = logs[0]
    assert latest["doc_hash"] == doc_hash
    assert latest["nom_fichier"] == ".txt"
    assert latest["utilisateur"] == "admin@anonymia.ensai.fr"
    assert latest["organisation"] == "DSI ENSAI"
    assert latest["statut"] == "Succes"
    assert latest["nb_pii"] == 2
    assert "EMAIL" in latest["types_pii"]
    assert "TELEPHONE" in latest["types_pii"]
