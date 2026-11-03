# Anonymia — Projet Informatique 2A ENSAI

**Anonymia** est une plateforme souveraine d'automatisation de la detection et du caviardage de donnees a caractere personnel (PII) contenues dans des documents textuels administratifs. Elle garantit la confidentialite des traitements grace a une approche hybride (Regex + LLM souverain) et une protection anti-injection de prompt en 3 couches.

---

## Structure du projet

| Element | Role |
| --- | --- |
| `backend/` | API REST asynchrone FastAPI, organisee en couches decouplees |
| `frontend/` | Interface graphique Streamlit multi-pages avec controle d'acces (RBAC) |
| `benchmarks/` | Module unifie d'evaluation et de benchmark PII (REDACT & Corpus Professeur) |
| `data/` | Scripts SQL de creation et de peuplement de la base PostgreSQL |
| `doc/` | Documentation de l'API (`doc/api_documentation.md`), suivi de projet, diagrammes UML et rapports |
| `.github/workflows/` | Pipeline d'integration continue (linting, tests et securite) |

### Architecture du Frontend (Streamlit)

L'interface utilisateur (`frontend/src/`) est structuree selon les ecrans fonctionnels specifies dans le rapport d'analyse :
- **Accueil (`app.py`) :** Tableau de bord de synthese, statut de connectivite et navigation rapide.
- **Authentification (`pages/1_Authentification.py`) :** Connexion, inscription et profils demo pour tester les habilitations.
- **Caviardage (`pages/2_Caviardage.py`) :** Saisie directe ou fichier `.txt`, choix de detection (Regex / Hybride LLM), strategie (Balises / Pseudonymes), alertes de securite en cas d'injection, mode degrade, comparaison avant/apres et telechargement.
- **Historique & Audit (`pages/3_Historique_Audit.py`) :** Registre de tracabilite sans texte brut ni PII (reserve aux superviseurs et administrateurs).
- **Administration (`pages/4_Administration.py`) :** Gestion des comptes (desactivation logique `actif = false`), roles et sessions actives.
- **Configuration LLM (`pages/5_Configuration.py`) :** Selection de l'infrastructure d'inference souveraine (Ollama local ou API SSPCloud) et reglage des delais d'expiration.

### Decoupage en couches du backend

```text
backend/src/
  controller/        Exposition HTTP : routes FastAPI, validation, codes de retour
  service/           Logique metier — ne connait ni HTTP ni SQL
  dao/               Acces aux donnees : SQL ecrit a la main avec psycopg (sans ORM)
  business_object/   Objets metier
  schema/            Modeles Pydantic — contrat d'echange avec le frontend
  utils/             Journalisation, variables d'environnement, securite
```

Le sens des dependances est strict : `controller` → `service` → `dao`.

---

## Installation

Les dependances sont gerees avec [uv](https://docs.astral.sh/uv/) :

```bash
uv sync --project backend
uv sync --project frontend --all-extras
```

## Configuration & Base de données

```bash
cp .env.example .env
```

Puis compléter les valeurs. **`.env` et les fichiers `.db` ne sont jamais commités (voir `.gitignore`).**

### Modes de base de données
- **Mode autonome SQLite (par défaut en local) :** Si `POSTGRES_HOST` n'est pas renseigné dans `.env`, l'application s'exécute immédiatement sur une base SQLite locale (`data/anonymia.db`) sans nécessiter d'installation externe ni Docker.
- **Mode PostgreSQL (Production / Docker) :** Renseigner les variables `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DATABASE` et `POSTGRES_SCHEMA` dans votre `.env`, ou démarrer le conteneur avec `docker compose up -d postgres`.

## Lancement

Dans deux terminaux distincts :

```bash
# Terminal 1 : API Backend (FastAPI)
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs

# Terminal 2 : Interface Frontend (Streamlit)
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8501
```

Au premier lancement, appeler `GET http://localhost:5000/reset_database` pour initialiser le schema.

## Documentation de l'API

L'API REST d'Anonymia dispose de plusieurs niveaux de documentation :
- **Documentation technique complète :** [Guide de l'API REST (`doc/api_documentation.md`)](doc/api_documentation.md) — spécifications des routes, schémas de requêtes/réponses, catalogue des PII, sécurité anti-injection et exemples de code (`curl`, Python).
- **Documentation interactive Swagger UI :** accessible sur `http://localhost:5000/docs` dès le lancement du backend.
- **Documentation alternative ReDoc :** accessible sur `http://localhost:5000/redoc`.

### Avec Docker

```bash
docker compose up --build -d     # backend, frontend et PostgreSQL
docker compose logs -f backend
docker compose down
```

### Sur le SSP Cloud

Lancer un service **VSCode-python** en ouvrant les ports 5000 et 8000, puis cloner ce depot et ouvrir le dossier comme racine de l'explorateur. Le script `onyxia_setup.sh` installe les extensions utiles.

Les services ne sont pas accessibles via *localhost* depuis un navigateur local : utiliser les URL publiques fournies par Onyxia (**Mes services** → **Ouvrir**).

---

## Benchmarks & Evaluation de la Detection (REDACT)

Anonymia integre un module d'evaluation unifie (`benchmarks/`) reposant sur un format pivot commun (`BenchmarkDocument` / `BenchmarkEntity`) permettant d'evaluer et comparer les performances de detection :
1. **Benchmark standard international REDACT** (*EMNLP 2026*, arXiv 2606.19881) : evalue sur le corpus officiel en francais metropolitain (543 documents complets ou echantillon verrouille de 40 documents).
2. **Corpus de reference enseignant** : corpus de 68 documents avec table de verite.

### Modes d'evaluation (`scorer.py`)
- **Partial Match (Defaut REDACT)** : chevauchement de span non vide (metrique de reference).
- **Exact Match** : bornes `start` et `end` strictement identiques.
- **Fuzzy Match** : Intersection sur Union (IoU) >= 0.5.
- Calcul automatique des metriques globales et par type : **Precision**, **Rappel**, **F1-score**, **F2-score** (pondere favorablement pour la confidentialite).

### 1. Téléchargement des données externes (Licence DATASET_TERMS.md)
Conformément à la licence REDACT et pour éviter les alertes de fuite de secrets sur GitHub, les données ne sont pas versionnées dans Git. Téléchargez-les simplement via :
```bash
# Option 1 : Échantillon officiel verrouillé (1 000 docs dont 40 FR - ~16 Mo)
uv run --project backend python -m benchmarks.fetch_redact --target sample

# Option 2 : Corpus complet (13 427 docs dont 543 FR - ~213 Mo)
uv run --project backend python -m benchmarks.fetch_redact --target full
```

### 2. Commandes d'évaluation
```bash
# Evaluation rapide sur l'echantillon officiel verrouille (40 documents FR)
uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method regex

# Evaluation complete sur les 543 documents francais
uv run --project backend python -m benchmarks.run_redact_benchmark --split full --method regex

# Evaluation restreinte aux entites divulguees reelles (disclosed=True)
uv run --project backend python -m benchmarks.run_redact_benchmark --split full --method regex --only-disclosed

# Evaluation avec detection hybride (Regex + LLM souverain)
uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method hybrid

# Evaluation sur le corpus enseignant (68 documents, data/documents/)
uv run --project backend python -m benchmarks.run_prof_benchmark --method regex --cercles 1,2
```

Pour plus de details sur l'alignement des 51 types de REDACT et la structure des adaptateurs, consultez la [documentation des benchmarks (`benchmarks/README.md`)](benchmarks/README.md).

---

## Qualite et Integration Continue

Les commandes suivantes sont executees par l'integration continue a chaque *push* :

```bash
# Backend : tests, couverture et linting
uv run --project backend coverage run -m pytest
uv run --project backend coverage report
uv run --project backend ruff check backend/src backend/tests
uv run --project backend bandit -r backend/src

# Frontend : linting et tests unitaires
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend pytest frontend/tests

# Rapport : mise a jour automatique des metriques de tests dans le README
python scripts/update_readme_tests.py --run --clean
```

L'etat du pipeline est consultable dans l'onglet **Actions** du depot GitHub. A chaque *push* sur la branche principale, le pipeline execute l'integralite des tests et met a jour automatiquement les tableaux ci-dessous.

<!-- TESTS_REPORT_START -->
## Rapport d'Exécution des Tests et Couverture

> *Dernière mise à jour automatique effectuée le **27/10/2026 à 13:44**.*

### 1. Synthèse par dossier

| Dossier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **backend** | 323 | **257** | 0 | 66 | **100%** | **89%** |
| **data** | 3 | **3** | 0 | 0 | **100%** | **100%** |
| **frontend** | 39 | **39** | 0 | 0 | **100%** | **63%** |
| **TOTAL** | **365** | **299** | **0** | **66** | **100%** | **83%** |

### 2. Tableau des fichiers groupés par dossier

| Dossier / Fichier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **📁 backend/src (fichiers sources)** | | | | | | |
| `src/business_object/audit_log.py` | — | — | — | — | — | **100%** |
| `src/business_object/document.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_entity.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_type.py` | — | — | — | — | — | **97%** |
| `src/business_object/user.py` | — | — | — | — | — | **100%** |
| `src/controller/admin_controller.py` | — | — | — | — | — | **78%** |
| `src/controller/auth_controller.py` | — | — | — | — | — | **100%** |
| `src/controller/redaction_controller.py` | — | — | — | — | — | **89%** |
| `src/dao/audit_log_dao.py` | — | — | — | — | — | **94%** |
| `src/dao/db_connection.py` | — | — | — | — | — | **74%** |
| `src/dao/db_metadata_dao.py` | — | — | — | — | — | **86%** |
| `src/dao/sqlite_adapter.py` | — | — | — | — | — | **78%** |
| `src/dao/user_dao.py` | — | — | — | — | — | **98%** |
| `src/main.py` | — | — | — | — | — | **68%** |
| `src/service/audit_service.py` | — | — | — | — | — | **100%** |
| `src/service/base_detector.py` | — | — | — | — | — | **90%** |
| `src/service/detection_service.py` | — | — | — | — | — | **64%** |
| `src/service/llm/injection_prefilter.py` | — | — | — | — | — | **100%** |
| `src/service/llm/llm_client.py` | — | — | — | — | — | **97%** |
| `src/service/llm/llm_detector.py` | — | — | — | — | — | **99%** |
| `src/service/llm/output_validator.py` | — | — | — | — | — | **100%** |
| `src/service/llm/system_prompt.py` | — | — | — | — | — | **100%** |
| `src/service/redaction_service.py` | — | — | — | — | — | **92%** |
| `src/service/regex_detector.py` | — | — | — | — | — | **96%** |
| `src/service/user_service.py` | — | — | — | — | — | **91%** |
| `src/service/validators.py` | — | — | — | — | — | **82%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **47%** |
| `src/utils/log_utils.py` | — | — | — | — | — | **89%** |
| `src/utils/reset_database.py` | — | — | — | — | — | **79%** |
| `src/utils/security.py` | — | — | — | — | — | **100%** |
| `src/utils/singleton.py` | — | — | — | — | — | **100%** |
| **📁 backend/tests/test_dao** | | | | | | |
| `test_audit_log_dao.py` | 3 | 3 | 0 | 0 | 100% | 94% (`audit_log_dao.py`) |
| `test_data_sql.py` | 3 | 3 | 0 | 0 | 100% | 86% (`data/*.sql`) |
| `test_db_metadata_dao.py` | 3 | 3 | 0 | 0 | 100% | 86% (`db_metadata_dao.py`) |
| `test_reset_database.py` | 2 | 2 | 0 | 0 | 100% | 79% (`reset_database.py`) |
| `test_user_dao.py` | 10 | 10 | 0 | 0 | 100% | 98% (`user_dao.py`) |
| **📁 backend/tests/test_service** | | | | | | |
| `test_audit_service.py` | 4 | 4 | 0 | 0 | 100% | 100% (`audit_service.py`) |
| `test_auth_admin_api.py` | 10 | 10 | 0 | 0 | 100% | 100% (`auth_controller.py`) |
| `test_e2e_contract.py` | 1 | 1 | 0 | 0 | 100% | 100% (`Pipeline E2E (Contrat API)`) |
| `test_integration_pipeline.py` | 9 | 9 | 0 | 0 | 100% | 100% (`Pipeline API (global)`) |
| `test_regex_detector_oop.py` | 6 | 6 | 0 | 0 | 100% | 82% (`validators.py`) |
| `test_user_service.py` | 9 | 9 | 0 | 0 | 100% | 91% (`user_service.py`) |
| **📁 backend/tests/test_service/tests_llm** | | | | | | |
| `test_adresse_postale.py` | 15 | 1 | 0 | 14 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_association.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_date.py` | 5 | 0 | 0 | 5 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_date_naissance.py` | 10 | 2 | 0 | 8 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_entreprise.py` | 4 | 0 | 0 | 4 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_injection_prefilter.py` | 41 | 41 | 0 | 0 | 100% | 100% (`injection_prefilter.py`) |
| `test_llm_client.py` | 40 | 40 | 0 | 0 | 100% | 97% (`llm_client.py`) |
| `test_llm_detector.py` | 32 | 32 | 0 | 0 | 100% | 99% (`llm_detector.py`) |
| `test_nationalite.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_nom_prenom.py` | 21 | 1 | 0 | 20 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_output_validator.py` | 14 | 14 | 0 | 0 | 100% | 100% (`output_validator.py`) |
| `test_poste.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_pseudo.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_system_prompt.py` | 7 | 7 | 0 | 0 | 100% | 100% (`system_prompt.py`) |
| `test_ville.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| **📁 backend/tests/test_service/tests_regex** | | | | | | |
| `test_adresse_ip.py` | 4 | 4 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_carte_bancaire.py` | 6 | 6 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_carte_identite.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_coordonnees_gps.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_email.py` | 5 | 5 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_iban.py` | 5 | 5 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_num_etudiant.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_num_tel.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_passeport.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_permis_conduire.py` | 3 | 3 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_plaque_immatriculation.py` | 5 | 5 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_regex_detector_edge_cases.py` | 6 | 6 | 0 | 0 | 100% | — |
| `test_securite_sociale.py` | 8 | 8 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| `test_telephone.py` | 5 | 5 | 0 | 0 | 100% | 96% (`regex_detector.py`) |
| **📁 data (scripts SQL)** | | | | | | |
| `init_db.sql` | — | — | — | — | — | **100%** |
| `pop_db.sql` | — | — | — | — | — | **100%** |
| `pop_db_test.sql` | — | — | — | — | — | **100%** |
| **📁 frontend/src (fichiers sources)** | | | | | | |
| `src/app.py` | — | — | — | — | — | **0%** |
| `src/pages/1_Authentification.py` | — | — | — | — | — | **66%** |
| `src/pages/2_Caviardage.py` | — | — | — | — | — | **34%** |
| `src/pages/3_Historique_Audit.py` | — | — | — | — | — | **79%** |
| `src/utils/api_client.py` | — | — | — | — | — | **92%** |
| `src/utils/auth_guard.py` | — | — | — | — | — | **94%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **100%** |
| `src/utils/log_init.py` | — | — | — | — | — | **100%** |
| **📁 frontend/tests** | | | | | | |
| `test_api_client.py` | 9 | 9 | 0 | 0 | 100% | 92% (`api_client.py`) |
| `test_auth_guard.py` | 11 | 11 | 0 | 0 | 100% | 94% (`auth_guard.py`) |
| `test_env_variables.py` | 4 | 4 | 0 | 0 | 100% | 47% (`env_variables.py`) |
| `test_log_init.py` | 4 | 4 | 0 | 0 | 100% | 100% (`log_init.py`) |
| `test_pages_audit.py` | 4 | 4 | 0 | 0 | 100% | 79% (`3_Historique_Audit.py`) |
| `test_pages_auth.py` | 4 | 4 | 0 | 0 | 100% | 66% (`1_Authentification.py`) |
| `test_pages_caviardage.py` | 3 | 3 | 0 | 0 | 100% | 34% (`2_Caviardage.py`) |
<!-- TESTS_REPORT_END -->
