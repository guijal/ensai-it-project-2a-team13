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
- **Configuration LLM (`pages/5_Configuration.py`) :** Configuration propre à chaque utilisateur avec chiffrement Fernet au repos, détection dynamique des modèles locaux et ajustement du timeout jusqu'à 180s.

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


### Sur le SSP Cloud

Lancer un service **VSCode-python** en ouvrant les ports 5000 et 8000, puis cloner ce depot et ouvrir le dossier comme racine de l'explorateur. Le script `onyxia_setup.sh` installe les extensions utiles.

Les services ne sont pas accessibles via *localhost* depuis un navigateur local : utiliser les URL publiques fournies par Onyxia (**Mes services** → **Ouvrir**).

---

## Suite de Benchmarks & Évaluation PII

Anonymia intègre un module d'évaluation unifié (`benchmarks/`) reposant sur un format pivot commun (`BenchmarkDocument` / `BenchmarkEntity`) pour mesurer et comparer scientifiquement la qualité de détection :
1. **Corpus Enseignant (68 documents réels, `data/documents/`)** : cas d'usage réels ENSAI (emails, formulaires, CV, courriers, fiches de paie). **Recommandé en local** pour les petits modèles (2B-3B) grâce à sa taille contenue (~863 caractères par document).
2. **Benchmark standard international REDACT** (*EMNLP 2026*, arXiv 2606.19881) : corpus long synthétique (543 documents complets ou échantillon de 40 documents).

### Commande Unique Simplifiée

Pour lancer n'importe quel benchmark avec une interface guidée :
```bash
uv run --project backend python -m benchmarks
```
- **Menu interactif** : sélection immédiate du benchmark (Corpus Enseignant ou REDACT) et de la méthode (Regex ou Hybride).
- **Persistance automatique dans `.env`** : le modèle sélectionné (ex: `qwen3.5:2b`, `ibm/granite4.2:3b`) est automatiquement sauvegardé dans la variable `LLM_MODEL` de votre fichier `.env` et réutilisé aux prochains lancements.
- **Rapports Markdown automatiques** : générés dans `doc/rapport_benchmark_prof.md` et `doc/rapport_benchmark_redact.md` (tableaux comparatifs, métriques F1/F2, latence, dégradation).

### Exécution Directe en Ligne de Commande (One-liners)
```bash
# 1. Évaluer le Corpus Enseignant (68 documents courts - Recommandé en local) :
uv run --project backend python -m benchmarks --benchmark prof

# 2. Changer de modèle LLM et l'enregistrer dans .env :
uv run --project backend python -m benchmarks --benchmark prof --model ibm/granite4.2:3b

# 3. Évaluer en mode Regex seul (haute vitesse, < 1s) :
uv run --project backend python -m benchmarks --benchmark prof --method regex

# 4. Évaluer le benchmark REDACT (sample de 40 documents FR) :
uv run --project backend python -m benchmarks --benchmark redact --split sample

# 5. Tester rapidement sur un échantillon restreint (ex: 5 documents) :
uv run --project backend python -m benchmarks --benchmark prof --limit 5
```

### Téléchargement des données externes REDACT (optionnel)
```bash
# Échantillon officiel verrouillé (40 docs FR - ~16 Mo) :
uv run --project backend python -m benchmarks.fetch_redact --target sample
```

Pour plus de détails sur les métriques (Exact, Partial, Fuzzy), l'analyse des documents sans PII et la résistance aux attaques adversariales, consultez la [documentation détaillée des benchmarks (`benchmarks/README.md`)](benchmarks/README.md).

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

> *Dernière mise à jour automatique effectuée le **20/11/2026 à 12:37**.*

### 1. Synthèse par dossier

| Dossier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **backend** | 503 | **429** | 0 | 74 | **100%** | **92%** |
| **data** | 3 | **3** | 0 | 0 | **100%** | **100%** |
| **frontend** | 97 | **97** | 0 | 0 | **100%** | **94%** |
| **TOTAL** | **603** | **529** | **0** | **74** | **100%** | **92%** |

### 2. Tableau des fichiers groupés par dossier

| Dossier / Fichier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **📁 backend/src (fichiers sources)** | | | | | | |
| `src/business_object/audit_log.py` | — | — | — | — | — | **100%** |
| `src/business_object/document.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_entity.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_type.py` | — | — | — | — | — | **97%** |
| `src/business_object/user.py` | — | — | — | — | — | **100%** |
| `src/business_object/user_llm_config.py` | — | — | — | — | — | **100%** |
| `src/controller/admin_controller.py` | — | — | — | — | — | **90%** |
| `src/controller/auth_controller.py` | — | — | — | — | — | **99%** |
| `src/controller/dependencies.py` | — | — | — | — | — | **89%** |
| `src/controller/redaction_controller.py` | — | — | — | — | — | **93%** |
| `src/dao/audit_log_dao.py` | — | — | — | — | — | **100%** |
| `src/dao/db_connection.py` | — | — | — | — | — | **74%** |
| `src/dao/db_metadata_dao.py` | — | — | — | — | — | **89%** |
| `src/dao/session_dao.py` | — | — | — | — | — | **94%** |
| `src/dao/sqlite_adapter.py` | — | — | — | — | — | **94%** |
| `src/dao/user_dao.py` | — | — | — | — | — | **92%** |
| `src/dao/user_llm_config_dao.py` | — | — | — | — | — | **78%** |
| `src/main.py` | — | — | — | — | — | **90%** |
| `src/service/audit_service.py` | — | — | — | — | — | **100%** |
| `src/service/base_detector.py` | — | — | — | — | — | **90%** |
| `src/service/db_metadata_service.py` | — | — | — | — | — | **100%** |
| `src/service/detection_service.py` | — | — | — | — | — | **86%** |
| `src/service/llm/injection_prefilter.py` | — | — | — | — | — | **100%** |
| `src/service/llm/llm_client.py` | — | — | — | — | — | **99%** |
| `src/service/llm/llm_client_pool.py` | — | — | — | — | — | **86%** |
| `src/service/llm/llm_detector.py` | — | — | — | — | — | **98%** |
| `src/service/llm/output_validator.py` | — | — | — | — | — | **100%** |
| `src/service/llm/system_prompt.py` | — | — | — | — | — | **100%** |
| `src/service/llm/url_validator.py` | — | — | — | — | — | **83%** |
| `src/service/ner_detector.py` | — | — | — | — | — | **100%** |
| `src/service/redaction_service.py` | — | — | — | — | — | **94%** |
| `src/service/regex_detector.py` | — | — | — | — | — | **97%** |
| `src/service/user_service.py` | — | — | — | — | — | **78%** |
| `src/service/validators.py` | — | — | — | — | — | **77%** |
| `src/utils/crypto_utils.py` | — | — | — | — | — | **83%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **88%** |
| `src/utils/log_utils.py` | — | — | — | — | — | **92%** |
| `src/utils/reset_database.py` | — | — | — | — | — | **79%** |
| `src/utils/security.py` | — | — | — | — | — | **85%** |
| `src/utils/singleton.py` | — | — | — | — | — | **100%** |
| **📁 backend/tests/test_dao** | | | | | | |
| `test_audit_log_dao.py` | 3 | 3 | 0 | 0 | 100% | 100% (`audit_log_dao.py`) |
| `test_data_sql.py` | 3 | 3 | 0 | 0 | 100% | 89% (`data/*.sql`) |
| `test_db_connection.py` | 2 | 2 | 0 | 0 | 100% | 74% (`db_connection.py`) |
| `test_db_metadata_dao.py` | 3 | 3 | 0 | 0 | 100% | 89% (`db_metadata_dao.py`) |
| `test_postgres_db.py` | 1 | 0 | 0 | 1 *(live)* | N/A | — |
| `test_reset_database.py` | 2 | 2 | 0 | 0 | 100% | 79% (`reset_database.py`) |
| `test_user_dao.py` | 10 | 10 | 0 | 0 | 100% | 92% (`user_dao.py`) |
| `test_user_llm_config_dao.py` | 8 | 8 | 0 | 0 | 100% | 78% (`user_llm_config_dao.py`) |
| **📁 backend/tests/test_service** | | | | | | |
| `test_api_multi_user_llm_config.py` | 4 | 4 | 0 | 0 | 100% | — |
| `test_audit_service.py` | 4 | 4 | 0 | 0 | 100% | 100% (`audit_service.py`) |
| `test_auth_admin_api.py` | 19 | 19 | 0 | 0 | 100% | 99% (`auth_controller.py`) |
| `test_e2e_contract.py` | 1 | 1 | 0 | 0 | 100% | 100% (`Pipeline E2E (Contrat API)`) |
| `test_e2e_full_chain.py` | 1 | 1 | 0 | 0 | 100% | — |
| `test_integration_pipeline.py` | 23 | 23 | 0 | 0 | 100% | 100% (`Pipeline API (global)`) |
| `test_regex_detector_oop.py` | 6 | 6 | 0 | 0 | 100% | 77% (`validators.py`) |
| `test_user_llm_pool.py` | 3 | 3 | 0 | 0 | 100% | — |
| `test_user_service.py` | 10 | 10 | 0 | 0 | 100% | 78% (`user_service.py`) |
| **📁 backend/tests/test_service/tests_llm** | | | | | | |
| `test_adresse_postale.py` | 15 | 1 | 0 | 14 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_association.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_date.py` | 5 | 0 | 0 | 5 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_date_naissance.py` | 10 | 2 | 0 | 8 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_entreprise.py` | 4 | 0 | 0 | 4 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_injection_prefilter.py` | 84 | 84 | 0 | 0 | 100% | 100% (`injection_prefilter.py`) |
| `test_llm_client.py` | 41 | 41 | 0 | 0 | 100% | 99% (`llm_client.py`) |
| `test_llm_detector.py` | 33 | 33 | 0 | 0 | 100% | 98% (`llm_detector.py`) |
| `test_nationalite.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_nom_prenom.py` | 21 | 1 | 0 | 20 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_output_validator.py` | 15 | 15 | 0 | 0 | 100% | 100% (`output_validator.py`) |
| `test_poste.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_pseudo.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_system_prompt.py` | 7 | 7 | 0 | 0 | 100% | 100% (`system_prompt.py`) |
| `test_ville.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| **📁 backend/tests/test_service/tests_ner** | | | | | | |
| `test_detection_service_ner.py` | 24 | 24 | 0 | 0 | 100% | — |
| `test_ner_detector.py` | 57 | 57 | 0 | 0 | 100% | 100% (`ner_detector.py`) |
| `test_ner_live.py` | 7 | 0 | 0 | 7 *(live)* | N/A | — |
| **📁 backend/tests/test_service/tests_regex** | | | | | | |
| `test_adresse_ip.py` | 4 | 4 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_carte_bancaire.py` | 6 | 6 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_carte_identite.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_coordonnees_gps.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_email.py` | 5 | 5 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_gen5_regex_quality.py` | 3 | 3 | 0 | 0 | 100% | — |
| `test_iban.py` | 5 | 5 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_num_etudiant.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_num_tel.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_passeport.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_permis_conduire.py` | 3 | 3 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_plaque_immatriculation.py` | 5 | 5 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_regex_detector_edge_cases.py` | 6 | 6 | 0 | 0 | 100% | — |
| `test_securite_sociale.py` | 8 | 8 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| `test_telephone.py` | 5 | 5 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| **📁 data (scripts SQL)** | | | | | | |
| `init_db.sql` | — | — | — | — | — | **100%** |
| `pop_db.sql` | — | — | — | — | — | **100%** |
| `pop_db_test.sql` | — | — | — | — | — | **100%** |
| **📁 frontend/src (fichiers sources)** | | | | | | |
| `src/app.py` | — | — | — | — | — | **100%** |
| `src/pages/1_Authentification.py` | — | — | — | — | — | **100%** |
| `src/pages/2_Caviardage.py` | — | — | — | — | — | **85%** |
| `src/pages/3_Historique_Audit.py` | — | — | — | — | — | **95%** |
| `src/pages/4_Administration.py` | — | — | — | — | — | **98%** |
| `src/pages/5_Configuration.py` | — | — | — | — | — | **91%** |
| `src/utils/api_client.py` | — | — | — | — | — | **94%** |
| `src/utils/auth_guard.py` | — | — | — | — | — | **91%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **100%** |
| `src/utils/log_init.py` | — | — | — | — | — | **100%** |
| **📁 frontend/tests** | | | | | | |
| `test_api_client.py` | 11 | 11 | 0 | 0 | 100% | 94% (`api_client.py`) |
| `test_app.py` | 9 | 9 | 0 | 0 | 100% | 100% (`app.py`) |
| `test_auth_guard.py` | 11 | 11 | 0 | 0 | 100% | 91% (`auth_guard.py`) |
| `test_env_variables.py` | 4 | 4 | 0 | 0 | 100% | 88% (`env_variables.py`) |
| `test_log_init.py` | 4 | 4 | 0 | 0 | 100% | 100% (`log_init.py`) |
| `test_pages_admin.py` | 14 | 14 | 0 | 0 | 100% | — |
| `test_pages_audit.py` | 12 | 12 | 0 | 0 | 100% | 95% (`3_Historique_Audit.py`) |
| `test_pages_auth.py` | 13 | 13 | 0 | 0 | 100% | 100% (`1_Authentification.py`) |
| `test_pages_caviardage.py` | 11 | 11 | 0 | 0 | 100% | 85% (`2_Caviardage.py`) |
| `test_pages_config.py` | 8 | 8 | 0 | 0 | 100% | — |
<!-- TESTS_REPORT_END -->
