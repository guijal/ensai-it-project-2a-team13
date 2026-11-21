# Anonymia — 2nd Year Computer Science Project at ENSAI

**Anonymia** is a sovereign platform for automating the detection and redaction of personally identifiable information (PII) contained in administrative text documents. It guarantees data privacy through a hybrid approach (regular expressions + sovereign LLMs) and a 3-layer prompt injection defense mechanism.

---

## Project Structure

| Directory / File | Role |
| --- | --- |
| `backend/` | Asynchronous FastAPI REST API, organized into decoupled layers |
| `frontend/` | Multi-page Streamlit web application with Role-Based Access Control (RBAC) |
| `benchmarks/` | Unified PII evaluation and benchmark module (REDACT & Instructor Corpus) |
| `data/` | SQL scripts for creating and seeding the PostgreSQL database |
| `doc/` | API documentation (`doc/api_documentation.md`), project tracking, UML diagrams, and reports |
| `.github/workflows/` | Continuous Integration pipeline (linting, tests, and security scanning) |

### Frontend Architecture (Streamlit)

The user interface (`frontend/src/`) is structured around the functional views specified in the requirements:
- **Home (`app.py`):** Executive dashboard, service connectivity status, and quick navigation.
- **Authentication (`pages/1_Authentification.py`):** Login, account creation, password management, and demo profiles for permission testing.
- **Redaction (`pages/2_Caviardage.py`):** Direct text input or `.txt` file upload, detection engine selection (Regex / Hybrid LLM / Direct LLM without PII), redaction strategy (Masking / Pseudonymization), prompt injection security alerts, degraded mode handling, before/after visual comparison, and redacted document export.
- **History & Audit (`pages/3_Historique_Audit.py`):** Traceability audit trail without plaintext or PII (restricted to supervisors and administrators).
- **Administration (`pages/4_Administration.py`):** Account management (soft deletion `actif = false`), role assignment, and active session revocation.
- **LLM Configuration (`pages/5_Configuration.py`):** Per-user configuration with Fernet encryption at rest, dynamic detection of local models, and timeout adjustment up to 180s.

### Backend Layered Architecture

```text
backend/src/
  controller/        HTTP exposition: FastAPI routes, validation, status codes
  service/           Business logic — decoupled from HTTP and SQL
  dao/               Data access: hand-crafted SQL with psycopg (no ORM)
  business_object/   Domain business entities
  schema/            Pydantic models — exchange contract with the frontend
  utils/             Logging, environment variables, security utilities
```

The dependency flow is strictly unidirectional: `controller` → `service` → `dao`.

---

## Installation

Dependencies are managed using [uv](https://docs.astral.sh/uv/):

```bash
uv sync --project backend
uv sync --project frontend --all-extras
```

## Configuration & Database

```bash
cp .env.example .env
```

Then fill in the desired settings. **`.env` and `.db` files are never committed to version control (see `.gitignore`).**

### Database Modes
- **Autonomous SQLite Mode (default locally):** If `POSTGRES_HOST` is not set in `.env`, the application automatically runs on a local SQLite database (`data/anonymia.db`) without requiring external setup or Docker.
- **PostgreSQL Mode (Production / Docker):** Configure the `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DATABASE`, and `POSTGRES_SCHEMA` variables in your `.env`, or start the database container with `docker compose up -d postgres`.

## Running the Application

In two separate terminals:

```bash
# Terminal 1: Backend API (FastAPI)
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs

# Terminal 2: Frontend Interface (Streamlit)
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8501
```

On first startup, call `GET http://localhost:5000/reset_database` to initialize the database schema.

## API Documentation

The Anonymia REST API offers multiple tiers of documentation:
- **Comprehensive Technical Documentation:** [REST API Guide (`doc/api_documentation.md`)](doc/api_documentation.md) — route specifications, request/response schemas, PII catalog, prompt injection defenses, and code examples (`curl`, Python).
- **Interactive Swagger UI:** Accessible at `http://localhost:5000/docs` as soon as the backend is started.
- **Alternative ReDoc Documentation:** Accessible at `http://localhost:5000/redoc`.

### On SSP Cloud (Onyxia)

Launch a **VSCode-python** service opening ports 5000 and 8000, then clone this repository and open the folder as the workspace root. The `onyxia_setup.sh` script installs recommended extensions.

Services are not reachable via *localhost* from your local browser: use the public URLs provided by Onyxia (**My services** → **Open**).

---

## Benchmark Suite & PII Evaluation

Anonymia includes a unified evaluation module (`benchmarks/`) based on a common pivot format (`BenchmarkDocument` / `BenchmarkEntity`) to scientifically measure and benchmark detection accuracy:
1. **Instructor Corpus (68 real documents, `data/documents/`)**: real-world ENSAI use cases (emails, forms, CVs, letters, payslips). **Recommended locally** for lightweight models (2B–3B) due to its contained size (~863 characters per document).
2. **Standard International REDACT Benchmark** (*EMNLP 2026*, arXiv 2606.19881): long synthetic corpus (543 full documents or 40-doc sample).

### Simplified Single Command

To launch any benchmark using the interactive terminal interface:
```bash
uv run --project backend python -m benchmarks
```
- **Interactive menu**: immediate selection of the benchmark (Instructor Corpus or REDACT) and detection method (Regex or Hybrid).
- **Automatic persistence in `.env`**: the chosen model (e.g., `qwen3.5:2b`, `ibm/granite4.2:3b`) is automatically saved to the `LLM_MODEL` variable in your `.env` file and reused in subsequent runs.
- **Automated Markdown reports**: generated in `doc/rapport_benchmark_prof.md` and `doc/rapport_benchmark_redact.md` (comparative tables, F1/F2 scores, latency, degradation analysis).

### Direct Command-Line Execution (One-liners)
```bash
# 1. Evaluate the Instructor Corpus (68 short documents - recommended locally):
uv run --project backend python -m benchmarks --benchmark prof

# 2. Change the LLM model and save it to .env:
uv run --project backend python -m benchmarks --benchmark prof --model ibm/granite4.2:3b

# 3. Evaluate in Regex-only mode (high speed, < 1s):
uv run --project backend python -m benchmarks --benchmark prof --method regex

# 4. Evaluate the REDACT benchmark (sample of 40 FR documents):
uv run --project backend python -m benchmarks --benchmark redact --split sample

# 5. Quickly test on a restricted sample (e.g., 5 documents):
uv run --project backend python -m benchmarks --benchmark prof --limit 5
```

### Downloading External REDACT Data (Optional)
```bash
# Official locked sample (40 FR docs - ~16 MB):
uv run --project backend python -m benchmarks.fetch_redact --target sample
```

For more details on evaluation metrics (Exact, Partial, Fuzzy), purity analysis on negative control documents, and prompt injection resilience, refer to the [detailed benchmark documentation (`benchmarks/README.md`)](benchmarks/README.md).

---

## Code Quality and Continuous Integration

The following checks are run by the CI pipeline on every *push*:

```bash
# Backend: tests, coverage, and linting
uv run --project backend coverage run -m pytest
uv run --project backend coverage report
uv run --project backend ruff check backend/src backend/tests
uv run --project backend bandit -r backend/src

# Frontend: linting and unit tests
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend pytest frontend/tests

# Report: automatically update test metrics in the README
python scripts/update_readme_tests.py --run --clean
```

Pipeline status can be viewed in the **Actions** tab of the GitHub repository. On every *push* to the main branch, the pipeline executes the full test suite and automatically updates the tables below.

<!-- TESTS_REPORT_START -->
## Test Execution and Coverage Report

> *Last automated update: **2026-11-20 at 20:17**.*

### 1. Summary by Directory

| Directory | Tests | Passed | Failed | Skipped | Success Rate | Code Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **backend** | 524 | **450** | 0 | 74 | **100%** | **92%** |
| **data** | 3 | **3** | 0 | 0 | **100%** | **100%** |
| **frontend** | 103 | **103** | 0 | 0 | **100%** | **93%** |
| **TOTAL** | **630** | **556** | **0** | **74** | **100%** | **92%** |

### 2. Files Grouped by Directory

| Directory / File | Tests | Passed | Failed | Skipped | Success Rate | Code Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **📁 backend/src (source files)** | | | | | | |
| `src/business_object/audit_log.py` | — | — | — | — | — | **100%** |
| `src/business_object/document.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_entity.py` | — | — | — | — | — | **100%** |
| `src/business_object/pii_type.py` | — | — | — | — | — | **97%** |
| `src/business_object/user.py` | — | — | — | — | — | **100%** |
| `src/business_object/user_llm_config.py` | — | — | — | — | — | **100%** |
| `src/controller/admin_controller.py` | — | — | — | — | — | **90%** |
| `src/controller/auth_controller.py` | — | — | — | — | — | **97%** |
| `src/controller/dependencies.py` | — | — | — | — | — | **89%** |
| `src/controller/redaction_controller.py` | — | — | — | — | — | **88%** |
| `src/dao/audit_log_dao.py` | — | — | — | — | — | **96%** |
| `src/dao/db_connection.py` | — | — | — | — | — | **74%** |
| `src/dao/db_metadata_dao.py` | — | — | — | — | — | **89%** |
| `src/dao/session_dao.py` | — | — | — | — | — | **94%** |
| `src/dao/sqlite_adapter.py` | — | — | — | — | — | **94%** |
| `src/dao/user_dao.py` | — | — | — | — | — | **100%** |
| `src/dao/user_llm_config_dao.py` | — | — | — | — | — | **78%** |
| `src/main.py` | — | — | — | — | — | **90%** |
| `src/service/audit_service.py` | — | — | — | — | — | **100%** |
| `src/service/base_detector.py` | — | — | — | — | — | **90%** |
| `src/service/db_metadata_service.py` | — | — | — | — | — | **100%** |
| `src/service/detection_service.py` | — | — | — | — | — | **87%** |
| `src/service/llm/injection_prefilter.py` | — | — | — | — | — | **100%** |
| `src/service/llm/llm_client.py` | — | — | — | — | — | **99%** |
| `src/service/llm/llm_client_pool.py` | — | — | — | — | — | **86%** |
| `src/service/llm/llm_detector.py` | — | — | — | — | — | **98%** |
| `src/service/llm/llm_direct_redactor.py` | — | — | — | — | — | **96%** |
| `src/service/llm/llm_judge.py` | — | — | — | — | — | **100%** |
| `src/service/llm/output_validator.py` | — | — | — | — | — | **100%** |
| `src/service/llm/system_prompt.py` | — | — | — | — | — | **100%** |
| `src/service/llm/url_validator.py` | — | — | — | — | — | **83%** |
| `src/service/ner_detector.py` | — | — | — | — | — | **100%** |
| `src/service/redaction_service.py` | — | — | — | — | — | **94%** |
| `src/service/regex_detector.py` | — | — | — | — | — | **97%** |
| `src/service/user_service.py` | — | — | — | — | — | **77%** |
| `src/service/validators.py` | — | — | — | — | — | **77%** |
| `src/utils/crypto_utils.py` | — | — | — | — | — | **83%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **88%** |
| `src/utils/log_utils.py` | — | — | — | — | — | **94%** |
| `src/utils/reset_database.py` | — | — | — | — | — | **79%** |
| `src/utils/security.py` | — | — | — | — | — | **85%** |
| `src/utils/singleton.py` | — | — | — | — | — | **100%** |
| **📁 backend/tests/test_dao** | | | | | | |
| `test_audit_log_dao.py` | 3 | 3 | 0 | 0 | 100% | 96% (`audit_log_dao.py`) |
| `test_data_sql.py` | 3 | 3 | 0 | 0 | 100% | 89% (`data/*.sql`) |
| `test_db_connection.py` | 2 | 2 | 0 | 0 | 100% | 74% (`db_connection.py`) |
| `test_db_metadata_dao.py` | 3 | 3 | 0 | 0 | 100% | 89% (`db_metadata_dao.py`) |
| `test_postgres_db.py` | 1 | 0 | 0 | 1 *(live)* | N/A | — |
| `test_reset_database.py` | 2 | 2 | 0 | 0 | 100% | 79% (`reset_database.py`) |
| `test_user_dao.py` | 11 | 11 | 0 | 0 | 100% | 100% (`user_dao.py`) |
| `test_user_llm_config_dao.py` | 8 | 8 | 0 | 0 | 100% | 78% (`user_llm_config_dao.py`) |
| **📁 backend/tests/test_service** | | | | | | |
| `test_api_multi_user_llm_config.py` | 4 | 4 | 0 | 0 | 100% | — |
| `test_audit_service.py` | 4 | 4 | 0 | 0 | 100% | 100% (`audit_service.py`) |
| `test_auth_admin_api.py` | 19 | 19 | 0 | 0 | 100% | 97% (`auth_controller.py`) |
| `test_change_password.py` | 4 | 4 | 0 | 0 | 100% | — |
| `test_e2e_contract.py` | 1 | 1 | 0 | 0 | 100% | 100% (`Pipeline E2E (API Contract)`) |
| `test_e2e_full_chain.py` | 1 | 1 | 0 | 0 | 100% | — |
| `test_integration_pipeline.py` | 26 | 26 | 0 | 0 | 100% | 100% (`Pipeline API (global)`) |
| `test_regex_detector_oop.py` | 6 | 6 | 0 | 0 | 100% | 77% (`validators.py`) |
| `test_user_llm_pool.py` | 3 | 3 | 0 | 0 | 100% | — |
| `test_user_service.py` | 10 | 10 | 0 | 0 | 100% | 77% (`user_service.py`) |
| **📁 backend/tests/test_service/tests_llm** | | | | | | |
| `test_adresse_postale.py` | 15 | 1 | 0 | 14 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_association.py` | 3 | 0 | 0 | 3 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_date.py` | 5 | 0 | 0 | 5 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_date_naissance.py` | 10 | 2 | 0 | 8 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_entreprise.py` | 4 | 0 | 0 | 4 *(live)* | N/A | 98% (`llm_detector.py (live)`) |
| `test_injection_prefilter.py` | 84 | 84 | 0 | 0 | 100% | 100% (`injection_prefilter.py`) |
| `test_llm_client.py` | 41 | 41 | 0 | 0 | 100% | 99% (`llm_client.py`) |
| `test_llm_detector.py` | 33 | 33 | 0 | 0 | 100% | 98% (`llm_detector.py`) |
| `test_llm_direct_redactor.py` | 7 | 7 | 0 | 0 | 100% | 96% (`llm_direct_redactor.py`) |
| `test_llm_judge.py` | 6 | 6 | 0 | 0 | 100% | 100% (`llm_judge.py`) |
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
| **📁 data (SQL scripts)** | | | | | | |
| `init_db.sql` | — | — | — | — | — | **100%** |
| `pop_db.sql` | — | — | — | — | — | **100%** |
| `pop_db_test.sql` | — | — | — | — | — | **100%** |
| **📁 frontend/src (source files)** | | | | | | |
| `src/app.py` | — | — | — | — | — | **100%** |
| `src/pages/1_Authentification.py` | — | — | — | — | — | **95%** |
| `src/pages/2_Caviardage.py` | — | — | — | — | — | **88%** |
| `src/pages/3_Historique_Audit.py` | — | — | — | — | — | **95%** |
| `src/pages/4_Administration.py` | — | — | — | — | — | **98%** |
| `src/pages/5_Configuration.py` | — | — | — | — | — | **91%** |
| `src/utils/api_client.py` | — | — | — | — | — | **100%** |
| `src/utils/auth_guard.py` | — | — | — | — | — | **91%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **100%** |
| `src/utils/log_init.py` | — | — | — | — | — | **100%** |
| **📁 frontend/tests** | | | | | | |
| `test_api_client.py` | 11 | 11 | 0 | 0 | 100% | 100% (`api_client.py`) |
| `test_app.py` | 9 | 9 | 0 | 0 | 100% | 100% (`app.py`) |
| `test_auth_guard.py` | 11 | 11 | 0 | 0 | 100% | 91% (`auth_guard.py`) |
| `test_env_variables.py` | 4 | 4 | 0 | 0 | 100% | 88% (`env_variables.py`) |
| `test_log_init.py` | 4 | 4 | 0 | 0 | 100% | 100% (`log_init.py`) |
| `test_pages_admin.py` | 14 | 14 | 0 | 0 | 100% | — |
| `test_pages_audit.py` | 12 | 12 | 0 | 0 | 100% | 95% (`3_Historique_Audit.py`) |
| `test_pages_auth.py` | 14 | 14 | 0 | 0 | 100% | 95% (`1_Authentification.py`) |
| `test_pages_caviardage.py` | 16 | 16 | 0 | 0 | 100% | 88% (`2_Caviardage.py`) |
| `test_pages_config.py` | 8 | 8 | 0 | 0 | 100% | — |
<!-- TESTS_REPORT_END -->
