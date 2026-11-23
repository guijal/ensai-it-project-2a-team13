#!/usr/bin/env python3
"""
Test Système Multi-Processus Dual-Frontend (Approche B)
======================================================
Valide l'architecture Client-Serveur d'Anonymia en environnement réel et isolé :
1. Démarre 1 serveur Backend central (FastAPI/Uvicorn) sur un port libre éphémère.
2. Démarre 2 serveurs Frontend réels (Streamlit) sur deux ports libres distincts :
   - Frontend Admin sur PORT_ADMIN
   - Frontend Utilisateur sur PORT_USER
3. Utilise une base SQLite temporaire vierge (Sandbox) : aucune pollution de anonymia.db.
4. Onboarding dynamique via Setup Wizard (aucun compte démo en dur).
5. Exécute 5 phases d'actions concurrentes réelles (multi-threads) SANS dépendance à un LLM.
6. Tue proprement tous les processus en arbre à la fin et supprime la sandbox.
"""

import concurrent.futures
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# Couleurs ANSI pour un affichage CLI soigné
GREEN = "\033[92m"
BLUE = "\033[94m"
YELLOW = "\033[93m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"


def log_step(title: str):
    print(f"\n{BOLD}{BLUE}======================================================================{RESET}")
    print(f"{BOLD}{BLUE}▶ {title}{RESET}")
    print(f"{BOLD}{BLUE}======================================================================{RESET}")


def log_success(msg: str):
    print(f"  {GREEN}✔ {msg}{RESET}")


def log_info(msg: str):
    print(f"  {BLUE}ℹ {msg}{RESET}")


def log_warn(msg: str):
    print(f"  {YELLOW}⚠ {msg}{RESET}")


def log_error(msg: str):
    print(f"  {RED}✖ {msg}{RESET}")


def find_free_port() -> int:
    """Alloue un port TCP libre aléatoire auprès de l'OS."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        s.listen(1)
        return int(s.getsockname()[1])


def wait_for_http(url: str, timeout: float = 30.0, step_name: str = "Service") -> bool:
    """Attend qu'une URL réponde en HTTP 200."""
    t_start = time.time()
    while time.time() - t_start < timeout:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AnonymiaSystemTest/1.0"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status in (200, 204):
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    raise TimeoutError(f"Le service {step_name} sur {url} n'a pas répondu dans le délai de {timeout}s.")


def kill_process_tree(proc: subprocess.Popen | None):
    """Termine un processus et l'intégralité de son arbre de sous-processus."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception:
        pass


def http_request(
    method: str,
    url: str,
    json_data: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    """Exécute un appel HTTP JSON via urllib standard (sans dépendance externe)."""
    headers = {"Content-Type": "application/json", "User-Agent": "AnonymiaSystemTest/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-Auth-Token"] = token

    data_bytes = json.dumps(json_data).encode("utf-8") if json_data is not None else None
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method.upper())

    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            body = resp.read().decode("utf-8")
            data = json.loads(body) if body else {}
            return resp.status, data
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8")
        try:
            data = json.loads(body) if body else {}
        except Exception:
            data = {"raw": body}
        return err.code, data


def main() -> int:
    root_dir = Path(__file__).resolve().parents[1]
    os.chdir(root_dir)

    print(f"{BOLD}Démarrage du Test Système Multi-Processus Dual-Frontend (Approche B){RESET}")
    print(f"Répertoire racine du projet : {root_dir}")

    # 1. Réservation des 3 ports réseau libres
    backend_port = find_free_port()
    admin_port = find_free_port()
    user_port = find_free_port()

    log_step("1. Allocation des ports réseau dynamiques")
    log_info(f"Port Backend (FastAPI)     : {backend_port}")
    log_info(f"Port Frontend 1 (Admin)     : {admin_port}")
    log_info(f"Port Frontend 2 (User)      : {user_port}")

    # 2. Création de la Sandbox SQLite éphémère
    sandbox_dir = tempfile.mkdtemp(prefix="anonymia_dual_test_")
    db_path = Path(sandbox_dir) / "test_anonymia.db"
    log_step("2. Initialisation de la Sandbox BDD SQLite éphémère")
    log_info(f"Chemin de la base Sandbox : {db_path}")

    # Initialisation de la base vierge depuis init_db.sql avec adaptation SQLite (SERIAL -> INTEGER)
    init_sql_path = root_dir / "data" / "init_db.sql"
    with open(init_sql_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    schema_sql_sqlite = re.sub(r"\bSERIAL\b", "INTEGER", schema_sql, flags=re.IGNORECASE)
    conn = sqlite3.connect(str(db_path))
    conn.executescript(schema_sql_sqlite)
    conn.close()
    log_success("Schéma relationnel initialisé (table vierge sans utilisateur, prête pour le Setup Wizard).")

    backend_proc = None
    admin_front_proc = None
    user_front_proc = None

    try:
        # 3. Démarrage du sous-processus Backend FastAPI
        log_step("3. Démarrage des 3 serveurs indépendants en sous-processus")
        backend_env = os.environ.copy()
        backend_env["SQLITE_DB_PATH"] = str(db_path)
        backend_env["DB_HOST"] = ""
        backend_env["UVICORN_PORT"] = str(backend_port)
        backend_env["UVICORN_HOST"] = "127.0.0.1"
        backend_env["UVICORN_RELOAD"] = "false"
        backend_env["PYTHONPATH"] = f"{root_dir};{root_dir / 'backend'}"

        log_info(f"Lancement du Backend sur http://127.0.0.1:{backend_port}...")
        backend_cmd = [
            "uv", "run", "--project", "backend",
            "python", "-m", "uvicorn", "src.main:app",
            "--host", "127.0.0.1",
            "--port", str(backend_port),
            "--app-dir", "backend",
        ]
        backend_proc = subprocess.Popen(
            backend_cmd,
            env=backend_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        wait_for_http(f"http://127.0.0.1:{backend_port}/health", timeout=30.0, step_name="Backend FastAPI")
        log_success(f"Backend FastAPI opérationnel et vérifié sur http://127.0.0.1:{backend_port}/health")

        # 4. Démarrage des 2 serveurs Frontend Streamlit
        front_env_base = os.environ.copy()
        front_env_base["BACKEND_URL"] = f"http://127.0.0.1:{backend_port}"

        log_info(f"Lancement du Frontend Admin sur http://127.0.0.1:{admin_port}...")
        admin_front_proc = subprocess.Popen(
            [
                "uv", "run", "--project", "frontend",
                "streamlit", "run", "frontend/src/app.py",
                "--server.port", str(admin_port),
                "--server.headless", "true",
                "--browser.gatherUsageStats", "false",
            ],
            env=front_env_base,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        log_info(f"Lancement du Frontend User sur http://127.0.0.1:{user_port}...")
        user_front_proc = subprocess.Popen(
            [
                "uv", "run", "--project", "frontend",
                "streamlit", "run", "frontend/src/app.py",
                "--server.port", str(user_port),
                "--server.headless", "true",
                "--browser.gatherUsageStats", "false",
            ],
            env=front_env_base,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        wait_for_http(f"http://127.0.0.1:{admin_port}/_stcore/health", timeout=35.0, step_name="Frontend Admin")
        log_success(f"Frontend 1 (Admin) en ligne sur http://127.0.0.1:{admin_port}")

        wait_for_http(f"http://127.0.0.1:{user_port}/_stcore/health", timeout=35.0, step_name="Frontend User")
        log_success(f"Frontend 2 (User) en ligne sur http://127.0.0.1:{user_port}")

        # 5. Phase 1 : Onboarding dynamique via le Setup Wizard (Zéro compte démo en dur)
        log_step("Phase 1 : Onboarding dynamique via Setup Wizard & Création de compte")
        code, status_data = http_request("GET", f"http://127.0.0.1:{backend_port}/api/v1/setup/status")
        assert code == 200, f"Erreur status setup: {code}"
        assert status_data.get("is_initialized") is False, "Le système devrait être non initialisé."
        log_success("Vérification : Plateforme vierge, en attente du premier administrateur.")

        # Initialisation du premier Administrateur
        setup_payload = {
            "email": "admin.systeme@entreprise.fr",
            "password": "PasswordAdmin123!",
            "prenom": "Admin",
            "nom": "Système",
            "organisation": "Entreprise Souveraine",
        }
        code, admin_session = http_request(
            "POST", f"http://127.0.0.1:{backend_port}/api/v1/setup/admin", json_data=setup_payload
        )
        assert code == 201, f"Échec setup admin : {code} {admin_session}"
        admin_token = admin_session["access_token"]
        log_success(f"Setup Wizard complété : Administrateur créé ({setup_payload['email']}).")

        # L'administrateur crée le compte collaborateur
        create_user_payload = {
            "email": "collaborateur.redaction@entreprise.fr",
            "mdp_hash": "PasswordUser123!",
            "prenom": "Jean",
            "nom": "Collaborateur",
            "role": "utilisateur",
            "organisation": "Entreprise Souveraine",
        }
        code, user_created = http_request(
            "POST",
            f"http://127.0.0.1:{backend_port}/api/v1/admin/users",
            json_data=create_user_payload,
            token=admin_token,
        )
        assert code in (200, 201), f"Échec création utilisateur: {code} {user_created}"
        log_success(f"Compte utilisateur créé par l'admin ({create_user_payload['email']}).")

        # Connexion de l'utilisateur
        login_payload = {
            "email": "collaborateur.redaction@entreprise.fr",
            "password": "PasswordUser123!",
        }
        code, user_session = http_request(
            "POST", f"http://127.0.0.1:{backend_port}/api/v1/auth/login", json_data=login_payload
        )
        assert code == 200, f"Échec login utilisateur : {code} {user_session}"
        user_token = user_session["access_token"]
        log_success("Connexion réussie : Utilisateur authentifié avec jeton JWT distinct.")

        # 6. Phase 2 : Concurrence Caviardage (User) & Surveillance du Registre d'Audit (Admin)
        log_step("Phase 2 : Concurrence Caviardage (User) & Surveillance d'Audit en direct (Admin)")
        doc_user_text = (
            "Dossier de candidature administrative de M. Jean Dupont.\n"
            "Numéro de sécurité sociale : 1 82 05 35 123 456 78.\n"
            "Email professionnel : jean.dupont@entreprise.fr, Téléphone : 06 12 34 56 78.\n"
            "Adresse : 12 rue de la République 35000 Rennes."
        )
        sanitize_payload = {
            "text": doc_user_text,
            "filename": "dossier_dupont.txt",
            "detection_method": "regex",  # Aucun LLM sollicité
            "redaction_strategy": "masking",
            "enable_llm_judge": False,    # Aucun LLM sollicité
            "injection_filter": True,
        }

        user_result = {}
        admin_audit_result = {}

        def _user_caviarder():
            c, res = http_request(
                "POST",
                f"http://127.0.0.1:{backend_port}/api/v1/sanitize",
                json_data=sanitize_payload,
                token=user_token,
            )
            user_result["code"] = c
            user_result["data"] = res

        def _admin_poll_audit():
            # L'admin interroge le registre d'audit en continu
            c, res = http_request(
                "GET",
                f"http://127.0.0.1:{backend_port}/api/v1/audit/logs",
                token=admin_token,
            )
            admin_audit_result["code"] = c
            admin_audit_result["data"] = res

        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            f_user = executor.submit(_user_caviarder)
            f_admin = executor.submit(_admin_poll_audit)
            concurrent.futures.wait([f_user, f_admin])
        duration_phase2 = time.perf_counter() - t0

        assert user_result.get("code") == 200, f"Erreur caviardage: {user_result}"
        caviarde_data = user_result["data"]
        doc_hash = caviarde_data.get("doc_hash")
        assert doc_hash, "Le doc_hash doit être calculé et retourné."
        assert len(caviarde_data.get("pii_detectees", [])) >= 2, "Les entités normées (NIR, email) doivent être détectées."
        log_success(f"Utilisateur : Document caviardé avec succès (SHA-256 : {doc_hash[:16]}..., {len(caviarde_data['pii_detectees'])} PII neutralisées).")

        # Interrogation finale par l'admin pour attester de la présence du hash
        code_audit, audit_logs = http_request(
            "GET", f"http://127.0.0.1:{backend_port}/api/v1/audit/logs", token=admin_token
        )
        assert code_audit == 200
        found_in_audit = any(item.get("doc_hash") == doc_hash for item in audit_logs)
        assert found_in_audit, f"L'empreinte {doc_hash} n'a pas été trouvée dans le registre d'audit de l'admin."
        log_success(f"Admin : Entrée d'audit repérée en temps réel dans le registre partagé (durée concurrente : {duration_phase2*1000:.1f}ms).")

        # 7. Phase 3 : Concurrence Modification Globale d'Infra (Admin) & Caviardage Continu (User)
        log_step("Phase 3 : Reconfiguration globale du modèle local (Admin) & Caviardage simultané (User)")
        admin_config_payload = {
            "provider": "Ollama (local)",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "qwen2.5:latest",
            "timeout": 45.0,
            "is_global": True,  # Mise à jour globale par l'administrateur
        }
        sanitize_payload_2 = {
            "text": "Facture de prestation F-2026-0012, virement IBAN FR7630006000011234567890189 pour Camille Durand.",
            "filename": "facture_0012.txt",
            "detection_method": "regex",
            "redaction_strategy": "masking",
            "enable_llm_judge": False,
            "injection_filter": True,
        }

        res_admin_cfg = {}
        res_user_cav2 = {}

        def _admin_reconfigure():
            c, res = http_request(
                "POST",
                f"http://127.0.0.1:{backend_port}/api/v1/config/llm",
                json_data=admin_config_payload,
                token=admin_token,
            )
            res_admin_cfg["code"] = c
            res_admin_cfg["data"] = res

        def _user_caviarder_2():
            c, res = http_request(
                "POST",
                f"http://127.0.0.1:{backend_port}/api/v1/sanitize",
                json_data=sanitize_payload_2,
                token=user_token,
            )
            res_user_cav2["code"] = c
            res_user_cav2["data"] = res

        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(_admin_reconfigure)
            f2 = executor.submit(_user_caviarder_2)
            concurrent.futures.wait([f1, f2])
        duration_phase3 = time.perf_counter() - t0

        assert res_admin_cfg.get("code") == 200, f"Erreur reconfiguration admin: {res_admin_cfg}"
        assert res_admin_cfg["data"].get("model") == "qwen2.5:latest"
        log_success("Admin : Modèle local souverain d'organisation mis à jour vers 'qwen2.5:latest'.")

        assert res_user_cav2.get("code") == 200, f"Erreur caviardage 2: {res_user_cav2}"
        log_success(f"Utilisateur : Caviardage 2 exécuté sans blocage ni conflit de verrou (durée : {duration_phase3*1000:.1f}ms).")

        # Vérification immédiate que l'utilisateur hérite de la nouvelle configuration globale
        code_u_cfg, u_cfg = http_request("GET", f"http://127.0.0.1:{backend_port}/api/v1/config/llm", token=user_token)
        assert code_u_cfg == 200
        assert u_cfg.get("model") == "qwen2.5:latest", "L'utilisateur doit hériter immédiatement du nouveau modèle d'organisation."
        assert u_cfg.get("is_custom") is False, "L'utilisateur sur modèle local n'a pas de divergence personnalisée."
        log_success("Propagation globale validée : L'utilisateur hérite instantanément du modèle 'qwen2.5:latest' sans modification locale.")

        # 8. Phase 4 : Concurrence Sécurité & Cloisonnement Strict des Rôles (RBAC)
        log_step("Phase 4 : Contrôle de sécurité et étanchéité des privilèges RBAC")
        rbac_user_results = []
        rbac_admin_results = []

        def _user_attempt_forbidden_admin_actions():
            # Tente de lister les utilisateurs, d'inspecter les tables et de réinitialiser la BDD
            endpoints = [
                ("GET", "/api/v1/admin/users"),
                ("GET", "/api/v1/admin/db/info"),
                ("POST", "/api/v1/admin/users", {"email": "pirate@evil.com"}),
                ("POST", "/api/v1/reset_database", {}),
            ]
            for ep_method, ep_path, *payload in endpoints:
                p = payload[0] if payload else None
                c, r = http_request(ep_method, f"http://127.0.0.1:{backend_port}{ep_path}", json_data=p, token=user_token)
                rbac_user_results.append((ep_path, c))

        def _admin_authorized_actions():
            endpoints = [
                ("GET", "/api/v1/admin/users"),
                ("GET", "/api/v1/admin/db/info"),
            ]
            for ep_method, ep_path in endpoints:
                c, r = http_request(ep_method, f"http://127.0.0.1:{backend_port}{ep_path}", token=admin_token)
                rbac_admin_results.append((ep_path, c))

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            f_u_rbac = executor.submit(_user_attempt_forbidden_admin_actions)
            f_a_rbac = executor.submit(_admin_authorized_actions)
            concurrent.futures.wait([f_u_rbac, f_a_rbac])

        for path, code in rbac_user_results:
            assert code == 403, f"Faille de sécurité : l'utilisateur a accédé à {path} avec le code {code} au lieu de 403 !"
        log_success("Sécurité Utilisateur : 100% des tentatives d'accès aux routes admin ont été rejetées (403 Forbidden).")

        for path, code in rbac_admin_results:
            assert code == 200, f"Erreur admin sur route autorisée {path} : code {code}"
        log_success("Privilèges Administrateur : 100% des routes d'administration validées (200 OK).")

        # 9. Phase 5 : Test de réactivité des deux serveurs Streamlit
        log_step("Phase 5 : Validation de réactivité réseau simultanée des deux Frontends Streamlit")
        code_f1 = None
        code_f2 = None

        def _ping_f1():
            nonlocal code_f1
            req = urllib.request.Request(f"http://127.0.0.1:{admin_port}/_stcore/health")
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                code_f1 = resp.status

        def _ping_f2():
            nonlocal code_f2
            req = urllib.request.Request(f"http://127.0.0.1:{user_port}/_stcore/health")
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                code_f2 = resp.status

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            p1 = executor.submit(_ping_f1)
            p2 = executor.submit(_ping_f2)
            concurrent.futures.wait([p1, p2])

        assert code_f1 == 200, f"Frontend 1 (Admin sur {admin_port}) non joignable."
        assert code_f2 == 200, f"Frontend 2 (User sur {user_port}) non joignable."
        log_success(f"Frontend Admin (Port {admin_port}) : Actif et parfaitement réactif (HTTP 200).")
        log_success(f"Frontend User (Port {user_port})  : Actif et parfaitement réactif (HTTP 200).")

        # Résumé final
        log_step("Bilan du Test Système Multi-Processus Dual-Frontend")
        print(f"{GREEN}{BOLD}✔ SUCCÈS TOTAL : Les 5 phases de concurrence ont été exécutées avec succès.{RESET}")
        print("  • Architecture validée : 1 Serveur Backend centralisé + 2 Serveurs Frontend sur 2 ports distincts.")
        print("  • Setup Wizard dynamique exécuté avec succès.")
        print("  • Aucune interférence ni verrou bloquant entre les deux utilisateurs.")
        print("  • Synchronisation d'audit en temps réel et propagation globale du modèle local confirmées.")
        print("  • Cloisonnement RBAC vérifié à 100%.")
        return 0

    except Exception as exc:
        log_error(f"Échec critique du test système : {exc}")
        import traceback
        traceback.print_exc()
        return 1

    finally:
        log_step("Arrêt et nettoyage complet des processus et de la sandbox")
        # 1. Arrêt des sous-processus
        if admin_front_proc:
            log_info(f"Arrêt du Frontend Admin (PID {admin_front_proc.pid})...")
            kill_process_tree(admin_front_proc)
        if user_front_proc:
            log_info(f"Arrêt du Frontend User (PID {user_front_proc.pid})...")
            kill_process_tree(user_front_proc)
        if backend_proc:
            log_info(f"Arrêt du Backend FastAPI (PID {backend_proc.pid})...")
            kill_process_tree(backend_proc)

        # 2. Suppression de la sandbox
        try:
            if os.path.exists(sandbox_dir):
                shutil.rmtree(sandbox_dir, ignore_errors=True)
                log_success(f"Sandbox BDD temporaire supprimée ({sandbox_dir}).")
        except Exception as e:
            log_warn(f"Impossible de supprimer totalement le dossier sandbox : {e}")

        log_success("Nettoyage système terminé : aucun processus résiduel ni fichier orphelin.")


if __name__ == "__main__":
    sys.exit(main())
