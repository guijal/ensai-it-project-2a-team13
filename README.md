# Anonymia — Projet Informatique 2A ENSAI

**Anonymia** est une plateforme souveraine d'automatisation de la detection et du caviardage de donnees a caractere personnel (PII) contenues dans des documents textuels administratifs. Elle garantit la confidentialite des traitements grace a une approche hybride (Regex + LLM souverain) et une protection anti-injection de prompt en 3 couches.

---

## Structure du projet

| Element | Role |
| --- | --- |
| `backend/` | API REST asynchrone FastAPI, organisee en couches decouplees |
| `frontend/` | Interface graphique Streamlit multi-pages avec controle d'acces (RBAC) |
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

## Configuration

```bash
cp .env.example .env
```

Puis completer les valeurs. **`.env` n'est jamais commite.**

## Lancement

Dans deux terminaux distincts :

```bash
# Terminal 1 : API Backend (FastAPI)
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs

# Terminal 2 : Interface Frontend (Streamlit)
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8000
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

> *Dernière mise à jour automatique effectuée le **21/10/2026 à 16:52**.*

### 1. Synthèse par dossier

| Dossier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **backend** | 277 | **211** | 0 | 66 | **100%** | **84%** |
| **frontend** | 28 | **28** | 0 | 0 | **100%** | **66%** |
| **TOTAL** | **305** | **239** | **0** | **66** | **100%** | **81%** |

### 2. Tableau des fichiers groupés par dossier

| Dossier / Fichier | Nb tests | Réussis | Échoués | Ignorés / Skippés | Taux de succès | Couverture du code |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **📁 backend/src (fichiers sources)** | | | | | | |
| `src/business_object/document.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_entity.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_type.py` | — | — | — | — | — | **97%** |
| `src/controller/caviardage_controller.py` | — | — | — | — | — | **91%** |
| `src/dao/db_connection.py` | — | — | — | — | — | **80%** |
| `src/main.py` | — | — | — | — | — | **66%** |
| `src/service/base_detector.py` | — | — | — | — | — | **90%** |
| `src/service/detecteur_regex.py` | — | — | — | — | — | **100%** |
| `src/service/detection_service.py` | — | — | — | — | — | **64%** |
| `src/service/llm/injection_prefilter.py` | — | — | — | — | — | **100%** |
| `src/service/llm/llm_client.py` | — | — | — | — | — | **98%** |
| `src/service/llm/llm_detector.py` | — | — | — | — | — | **99%** |
| `src/service/llm/output_validator.py` | — | — | — | — | — | **100%** |
| `src/service/llm/system_prompt.py` | — | — | — | — | — | **100%** |
| `src/service/redaction_service.py` | — | — | — | — | — | **92%** |
| `src/service/validators.py` | — | — | — | — | — | **83%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **47%** |
| `src/utils/log_utils.py` | — | — | — | — | — | **50%** |
| `src/utils/reset_database.py` | — | — | — | — | — | **30%** |
| `src/utils/security.py` | — | — | — | — | — | **0%** |
| `src/utils/singleton.py` | — | — | — | — | — | **43%** |
| **📁 backend/tests/test_service** | | | | | | |
| `test_integration_pipeline.py` | 8 | 8 | 0 | 0 | 100% | 100% (`Pipeline API (global)`) |
| `test_regex_detector_oop.py` | 6 | 6 | 0 | 0 | 100% | 83% (`validators.py`) |
| **📁 backend/tests/test_service/tests_llm** | | | | | | |
| `test_adresse_postale.py` | 15 | 1 | 0 | 14 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_association.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_date.py` | 5 | 0 | 0 | 5 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_date_naissance.py` | 10 | 2 | 0 | 8 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_entreprise.py` | 4 | 0 | 0 | 4 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_injection_prefilter.py` | 41 | 41 | 0 | 0 | 100% | 100% (`injection_prefilter.py`) |
| `test_llm_client.py` | 40 | 40 | 0 | 0 | 100% | 98% (`llm_client.py`) |
| `test_llm_detector.py` | 32 | 32 | 0 | 0 | 100% | 99% (`llm_detector.py`) |
| `test_nationalite.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_nom_prenom.py` | 21 | 1 | 0 | 20 *(live)* | 100% | 99% (`llm_detector.py (live)`) |
| `test_output_validator.py` | 14 | 14 | 0 | 0 | 100% | 100% (`output_validator.py`) |
| `test_poste.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_pseudo.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| `test_system_prompt.py` | 7 | 7 | 0 | 0 | 100% | 100% (`system_prompt.py`) |
| `test_ville.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 99% (`llm_detector.py (live)`) |
| **📁 backend/tests/test_service/tests_regex** | | | | | | |
| `test_adresse_ip.py` | 4 | 4 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_carte_bancaire.py` | 6 | 6 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_carte_identite.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_coordonnees_gps.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_email.py` | 5 | 5 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_iban.py` | 5 | 5 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_num_etudiant.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_num_tel.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_passeport.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_permis_conduire.py` | 3 | 3 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_plaque_immatriculation.py` | 5 | 5 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_regex_detector_edge_cases.py` | 6 | 6 | 0 | 0 | 100% | — |
| `test_securite_sociale.py` | 5 | 5 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| `test_telephone.py` | 5 | 5 | 0 | 0 | 100% | 100% (`detecteur_regex.py`) |
| **📁 frontend/src (fichiers sources)** | | | | | | |
| `src/app.py` | — | — | — | — | — | **0%** |
| `src/utils/api_client.py` | — | — | — | — | — | **90%** |
| `src/utils/auth_guard.py` | — | — | — | — | — | **94%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **100%** |
| `src/utils/log_init.py` | — | — | — | — | — | **100%** |
| **📁 frontend/tests** | | | | | | |
| `test_api_client.py` | 9 | 9 | 0 | 0 | 100% | 90% (`api_client.py`) |
| `test_auth_guard.py` | 11 | 11 | 0 | 0 | 100% | 94% (`auth_guard.py`) |
| `test_env_variables.py` | 4 | 4 | 0 | 0 | 100% | 47% (`env_variables.py`) |
| `test_log_init.py` | 4 | 4 | 0 | 0 | 100% | 100% (`log_init.py`) |
<!-- TESTS_REPORT_END -->
