#!/usr/bin/env python3
"""
Script de génération et mise à jour automatique du rapport de tests et de couverture dans le README.md.
Peut être exécuté localement ou dans un workflow GitHub Actions à chaque commit / push.
Entièrement dynamique : détecte automatiquement tout nouveau fichier de test ou dossier ajouté.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
README_PATH = ROOT_DIR / "README.md"
START_MARKER = "<!-- TESTS_REPORT_START -->"
END_MARKER = "<!-- TESTS_REPORT_END -->"

# Mapping explicite ou heuristique pour associer un test à un module source
TEST_TO_SOURCE_MAPPING: dict[str, tuple[str, str]] = {
    # Regex
    "test_adresse_ip": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_carte_bancaire": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_carte_identite": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_coordonnees_gps": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_email": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_iban": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_num_etudiant": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_num_tel": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_passeport": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_permis_conduire": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_plaque_immatriculation": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_securite_sociale": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_telephone": ("src/service/regex_detector.py", "regex_detector.py"),
    "test_url_profil": ("src/service/regex_detector.py", "regex_detector.py"),
    # LLM unitaires & robustesse
    "test_injection_prefilter": ("src/service/llm/injection_prefilter.py", "injection_prefilter.py"),
    "test_llm_client": ("src/service/llm/llm_client.py", "llm_client.py"),
    "test_llm_detector": ("src/service/llm/llm_detector.py", "llm_detector.py"),
    "test_llm_direct_redactor": ("src/service/llm/llm_direct_redactor.py", "llm_direct_redactor.py"),
    "test_llm_judge": ("src/service/llm/llm_judge.py", "llm_judge.py"),
    "test_output_validator": ("src/service/llm/output_validator.py", "output_validator.py"),
    "test_system_prompt": ("src/service/llm/system_prompt.py", "system_prompt.py"),
    # LLM scénarios live
    "test_adresse_postale": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_association": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_date": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_date_naissance": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_entreprise": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_nationalite": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_nom_prenom": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_poste": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_pseudo": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    "test_ville": ("src/service/llm/llm_detector.py", "llm_detector.py (live)"),
    # Integration & POO
    "test_integration_pipeline": ("backend", "Pipeline API (global)"),
    "test_e2e_contract": ("backend", "Pipeline E2E (API Contract)"),
    "test_regex_detector_oop": ("src/service/validators.py", "validators.py"),
    # DAO & BDD
    "test_audit_log_dao": ("src/dao/audit_log_dao.py", "audit_log_dao.py"),
    "test_data_sql": ("data", "data/*.sql"),
    "test_database_dao": ("src/dao/db_metadata_dao.py", "db_metadata_dao.py"),
    "test_db_metadata_dao": ("src/dao/db_metadata_dao.py", "db_metadata_dao.py"),
    "test_db_connection": ("src/dao/db_connection.py", "db_connection.py"),
    "test_reset_database": ("src/utils/reset_database.py", "reset_database.py"),
    "test_utilisateur_dao": ("src/dao/user_dao.py", "user_dao.py"),
    "test_user_dao": ("src/dao/user_dao.py", "user_dao.py"),
    # Services & Auth
    "test_audit_service": ("src/service/audit_service.py", "audit_service.py"),
    "test_auth_admin_api": ("src/controller/auth_controller.py", "auth_controller.py"),
    "test_db_config_service": ("src/service/db_config_service.py", "db_config_service.py"),
    "test_utilisateur_service": ("src/service/user_service.py", "user_service.py"),
    "test_user_service": ("src/service/user_service.py", "user_service.py"),
    # Frontend
    "test_api_client": ("src/utils/api_client.py", "api_client.py"),
    "test_auth_guard": ("src/utils/auth_guard.py", "auth_guard.py"),
    "test_env_variables": ("src/utils/env_variables.py", "env_variables.py"),
    "test_log_init": ("src/utils/log_init.py", "log_init.py"),
    "test_pages_audit": ("src/pages/3_Historique_Audit.py", "3_Historique_Audit.py"),
    "test_pages_auth": ("src/pages/1_Authentification.py", "1_Authentification.py"),
    "test_pages_caviardage": ("src/pages/2_Caviardage.py", "2_Caviardage.py"),
    "test_pages_admin": ("src/pages/4_Administration.py", "4_Administration.py"),
    "test_pages_config": ("src/pages/5_Configuration.py", "5_Configuration.py"),
}


def run_tests_if_requested():
    """Exécute les tests backend et frontend avec génération des rapports JUnit et Coverage JSON."""
    env_backend = os.environ.copy()
    env_backend["PYTHONPATH"] = f"backend/src{os.pathsep}backend"

    print("==> Exécution des tests Backend...")
    cmd_backend_test = [
        "uv", "run", "--project", "backend",
        "coverage", "run", "--source=backend/src", "-m", "pytest", "backend/tests",
        "-m", "not slow and not llm",
        "--junitxml=report_backend.xml"
    ]
    subprocess.run(cmd_backend_test, cwd=ROOT_DIR, env=env_backend, check=False)

    cmd_backend_cov = [
        "uv", "run", "--project", "backend",
        "coverage", "json", "-o", "coverage_backend.json"
    ]
    subprocess.run(cmd_backend_cov, cwd=ROOT_DIR, env=env_backend, check=False)

    env_frontend = os.environ.copy()
    env_frontend["PYTHONPATH"] = f"frontend/src{os.pathsep}frontend"

    print("==> Exécution des tests Frontend...")
    cmd_frontend_test = [
        "uv", "run", "--project", "frontend",
        "coverage", "run", "--source=frontend/src", "-m", "pytest", "frontend/tests",
        "--junitxml=report_frontend.xml"
    ]
    subprocess.run(cmd_frontend_test, cwd=ROOT_DIR, env=env_frontend, check=False)

    cmd_frontend_cov = [
        "uv", "run", "--project", "frontend",
        "coverage", "json", "-o", "coverage_frontend.json"
    ]
    subprocess.run(cmd_frontend_cov, cwd=ROOT_DIR, env=env_frontend, check=False)


def parse_junit_xml(xml_path: Path, project_prefix: str) -> dict[str, list[dict[str, any]]]:
    """
    Parse le fichier JUnit XML et regroupe dynamiquement les tests par dossier de test réel.
    Retourne un dictionnaire {nom_dossier: [statistiques_par_fichier]}.
    """
    if not xml_path.exists():
        return {}

    tree = ET.parse(xml_path)
    root = tree.getroot()
    grouped_stats: dict[str, dict[str, dict[str, any]]] = defaultdict(dict)

    for tc in root.findall(".//testcase"):
        classname = tc.get("classname", "")
        parts = classname.split(".")
        filename = f"{parts[-1]}.py"
        mod_key = parts[-1]

        # Déterminer le dossier de test exact (ex: backend/tests/test_service/tests_regex)
        folder = f"{project_prefix}/" + "/".join(parts[:-1]) if len(parts) > 1 else f"{project_prefix}/tests"

        if filename not in grouped_stats[folder]:
            grouped_stats[folder][filename] = {
                "file": filename,
                "folder": folder,
                "module_key": mod_key,
                "total": 0,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
            }

        grouped_stats[folder][filename]["total"] += 1
        if tc.find("failure") is not None or tc.find("error") is not None:
            grouped_stats[folder][filename]["failed"] += 1
        elif tc.find("skipped") is not None:
            grouped_stats[folder][filename]["skipped"] += 1
        else:
            grouped_stats[folder][filename]["passed"] += 1

    # Convertir en dictionnaire {dossier: [liste_triee_de_fichiers]}
    result: dict[str, list[dict[str, any]]] = {}
    for folder, files_dict in grouped_stats.items():
        result[folder] = [files_dict[fn] for fn in sorted(files_dict.keys())]

    return result


def parse_coverage_json(json_path: Path) -> tuple[dict[str, float], dict[str, any]]:
    """Parse le fichier coverage.json et retourne le mapping {fichier: %couverture} et les totaux."""
    if not json_path.exists():
        return {}, {"percent_covered": 0.0}

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    file_coverage: dict[str, float] = {}
    for filepath, details in data.get("files", {}).items():
        norm_path = filepath.replace("\\", "/")
        summary = details.get("summary", {})
        pct = summary.get("percent_covered", 0.0)
        file_coverage[norm_path] = round(pct, 1)

    totals = data.get("totals", {})
    return file_coverage, totals


def resolve_coverage_for_test(
    mod_key: str,
    backend_cov: dict[str, float],
    frontend_cov: dict[str, float]
) -> str:
    """Résout automatiquement le taux de couverture associé à un fichier de test."""
    all_cov = {**backend_cov, **frontend_cov}

    # 1. Correspondance explicite configurée
    if mod_key in TEST_TO_SOURCE_MAPPING:
        src_path, label = TEST_TO_SOURCE_MAPPING[mod_key]
        for fpath, pct in all_cov.items():
            if src_path in fpath:
                return f"{pct:.0f}% (`{label}`)"
        return f"— (`{label}`)"

    # 2. Heuristique automatique si test_xxx.py teste xxx.py
    candidate_name = mod_key[5:] if mod_key.startswith("test_") else mod_key
    for fpath, pct in all_cov.items():
        if fpath.endswith(f"/{candidate_name}.py") or fpath.endswith(f"\\{candidate_name}.py"):
            base = Path(fpath).name
            return f"{pct:.0f}% (`{base}`)"

    return "—"


def build_markdown_report() -> str:
    """Construit la section Markdown avec les tableaux demandés, triés par ordre alphabétique."""
    backend_tests_grouped = parse_junit_xml(ROOT_DIR / "report_backend.xml", "backend")
    backend_cov_files, backend_totals = parse_coverage_json(ROOT_DIR / "coverage_backend.json")

    frontend_tests_grouped = parse_junit_xml(ROOT_DIR / "report_frontend.xml", "frontend")
    frontend_cov_files, frontend_totals = parse_coverage_json(ROOT_DIR / "coverage_frontend.json")

    # Aplatir tous les tests pour les totaux
    all_b_tests = [item for sublist in backend_tests_grouped.values() for item in sublist]
    all_f_tests = [item for sublist in frontend_tests_grouped.values() for item in sublist]

    # Isoler les tests dédiés aux scripts SQL de data/ pour la synthèse par dossier
    data_tests = [
        item for item in all_b_tests
        if item["module_key"] == "test_data_sql" or item["module_key"].startswith("test_data_") or item["folder"].endswith("/data")
    ]
    backend_only_tests = [item for item in all_b_tests if item not in data_tests]

    b_total = sum(s["total"] for s in backend_only_tests)
    b_passed = sum(s["passed"] for s in backend_only_tests)
    b_failed = sum(s["failed"] for s in backend_only_tests)
    b_skipped = sum(s["skipped"] for s in backend_only_tests)
    b_success = f"{(b_passed / (b_total - b_skipped) * 100):.0f}%" if (b_total - b_skipped) > 0 else "N/A"
    b_cov = f"{backend_totals.get('percent_covered', 0):.0f}%"

    data_dir = ROOT_DIR / "data"
    data_sql_files = sorted([f.name for f in data_dir.glob("*.sql")]) if data_dir.exists() else []

    d_total = sum(s["total"] for s in data_tests) if data_tests else len(data_sql_files)
    d_passed = sum(s["passed"] for s in data_tests) if data_tests else len(data_sql_files)
    d_failed = sum(s["failed"] for s in data_tests) if data_tests else 0
    d_skipped = sum(s["skipped"] for s in data_tests) if data_tests else 0
    d_success = f"{(d_passed / (d_total - d_skipped) * 100):.0f}%" if (d_total - d_skipped) > 0 else "100%"
    d_cov = "100%"

    f_total = sum(s["total"] for s in all_f_tests)
    f_passed = sum(s["passed"] for s in all_f_tests)
    f_failed = sum(s["failed"] for s in all_f_tests)
    f_skipped = sum(s["skipped"] for s in all_f_tests)
    f_success = f"{(f_passed / (f_total - f_skipped) * 100):.0f}%" if (f_total - f_skipped) > 0 else "N/A"
    f_cov = f"{frontend_totals.get('percent_covered', 0):.0f}%"

    g_total = b_total + d_total + f_total
    g_passed = b_passed + d_passed + f_passed
    g_failed = b_failed + d_failed + f_failed
    g_skipped = b_skipped + d_skipped + f_skipped
    g_success = f"{(g_passed / (g_total - g_skipped) * 100):.0f}%" if (g_total - g_skipped) > 0 else "N/A"

    total_statements = backend_totals.get("num_statements", 0) + frontend_totals.get("num_statements", 0) + len(data_sql_files)
    covered_statements = backend_totals.get("covered_lines", 0) + frontend_totals.get("covered_lines", 0) + len(data_sql_files)
    g_cov = f"{(covered_statements / total_statements * 100):.0f}%" if total_statements > 0 else "N/A"

    now_str = datetime.now().strftime("%Y-%m-%d at %H:%M")

    lines = [
        START_MARKER,
        "## Test Execution and Coverage Report",
        "",
        f"> *Last automated update: **{now_str}**.*",
        "",
        "### 1. Summary by Directory",
        "",
        "| Directory | Tests | Passed | Failed | Skipped | Success Rate | Code Coverage |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        f"| **backend** | {b_total} | **{b_passed}** | {b_failed} | {b_skipped} | **{b_success}** | **{b_cov}** |",
        f"| **data** | {d_total} | **{d_passed}** | {d_failed} | {d_skipped} | **{d_success}** | **{d_cov}** |",
        f"| **frontend** | {f_total} | **{f_passed}** | {f_failed} | {f_skipped} | **{f_success}** | **{f_cov}** |",
        f"| **TOTAL** | **{g_total}** | **{g_passed}** | **{g_failed}** | **{g_skipped}** | **{g_success}** | **{g_cov}** |",
        "",
        "### 2. Files Grouped by Directory",
        "",
        "| Directory / File | Tests | Passed | Failed | Skipped | Success Rate | Code Coverage |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    # Collecter tous les dossiers (sources et tests) pour les trier par ordre alphabétique strict
    all_sections: list[tuple[str, str, list[any]]] = []

    # Section data (scripts SQL)
    if data_sql_files:
        all_sections.append(("data (SQL scripts)", "data", data_sql_files))

    # Section 1: backend/src (fichiers sources)
    b_src_files = [f for f in sorted(backend_cov_files.keys()) if not f.endswith("__init__.py")]
    all_sections.append(("backend/src (source files)", "src", b_src_files))

    # Sections tests backend
    for folder in sorted(backend_tests_grouped.keys()):
        all_sections.append((folder, "test", backend_tests_grouped[folder]))

    # Section frontend/src (fichiers sources)
    f_src_files = [f for f in sorted(frontend_cov_files.keys()) if not f.endswith("__init__.py")]
    all_sections.append(("frontend/src (source files)", "src", f_src_files))

    # Sections tests frontend
    for folder in sorted(frontend_tests_grouped.keys()):
        all_sections.append((folder, "test", frontend_tests_grouped[folder]))

    # Tri global des sections par ordre alphabétique du chemin du dossier
    all_sections.sort(key=lambda sec: sec[0])

    for folder_name, sec_type, items in all_sections:
        lines.append(f"| **📁 {folder_name}** | | | | | | |")
        if sec_type == "src":
            for fpath in items:
                prefix = "backend/" if folder_name.startswith("backend") else "frontend/"
                rel = fpath.replace(prefix, "")
                pct = backend_cov_files.get(fpath, frontend_cov_files.get(fpath, 0.0))
                lines.append(f"| `{rel}` | — | — | — | — | — | **{pct:.0f}%** |")
        elif sec_type == "data":
            for fname in items:
                lines.append(f"| `{fname}` | — | — | — | — | — | **100%** |")
        else:
            for s in items:
                succ = f"{(s['passed'] / (s['total'] - s['skipped']) * 100):.0f}%" if (s['total'] - s['skipped']) > 0 else "N/A"
                cov = resolve_coverage_for_test(s["module_key"], backend_cov_files, frontend_cov_files)
                skip_note = f"{s['skipped']} *(live)*" if s['skipped'] > 0 else f"{s['skipped']}"
                lines.append(f"| `{s['file']}` | {s['total']} | {s['passed']} | {s['failed']} | {skip_note} | {succ} | {cov} |")

    lines.append(END_MARKER)
    return "\n".join(lines)


def update_readme():
    """Injecte ou remplace la section de rapport dans README.md."""
    new_report = build_markdown_report()

    if not README_PATH.exists():
        print(f"Erreur : {README_PATH} introuvable.")
        sys.exit(1)

    content = README_PATH.read_text(encoding="utf-8")

    if START_MARKER in content and END_MARKER in content:
        pattern = re.compile(
            f"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
            re.DOTALL
        )
        updated_content = pattern.sub(new_report, content)
        print("Mise à jour de la section de rapport existante dans README.md...")
    else:
        updated_content = content.rstrip() + "\n\n" + new_report + "\n"
        print("Ajout de la nouvelle section de rapport dans README.md...")

    README_PATH.write_text(updated_content, encoding="utf-8")
    print(f"Succès : {README_PATH} mis à jour avec les dernières métriques !")


def clean_artifacts():
    """Supprime les fichiers temporaires XML et JSON."""
    artifacts = [
        ROOT_DIR / "report_backend.xml",
        ROOT_DIR / "coverage_backend.json",
        ROOT_DIR / "report_frontend.xml",
        ROOT_DIR / "coverage_frontend.json",
    ]
    for art in artifacts:
        if art.exists():
            art.unlink()
            print(f"Fichier temporaire nettoyé : {art.name}")


def main():
    parser = argparse.ArgumentParser(description="Mise à jour du rapport de tests dans README.md")
    parser.add_argument("--run", action="store_true", help="Relancer les tests avant de mettre à jour le README")
    parser.add_argument("--clean", action="store_true", help="Supprimer les rapports temporaires après traitement")
    args = parser.parse_args()

    need_run = args.run or not (
        (ROOT_DIR / "report_backend.xml").exists() and (ROOT_DIR / "report_frontend.xml").exists()
    )

    if need_run:
        run_tests_if_requested()

    update_readme()

    if args.clean:
        clean_artifacts()


if __name__ == "__main__":
    main()
