# Anonymia — 2nd Year Computer Science Project at ENSAI

**Anonymia** is a sovereign platform for automating the detection and redaction of personally identifiable information (PII) contained in administrative text documents. It guarantees data privacy through a hybrid approach (regular expressions + sovereign LLMs) and a 3-layer prompt injection defense mechanism.

---

## Project Structure

| Directory / File | Role |
| --- | --- |
| `backend/` | Asynchronous FastAPI REST API, organized into decoupled layers (own `backend/pyproject.toml`) |
| `frontend/` | Multi-page Streamlit web application with Role-Based Access Control (RBAC) (own `frontend/pyproject.toml`) |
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
- **Administration (`pages/4_Administration.py`):** User account lifecycle (creation, role assignment, deactivation, session revocation), direct database explorer (DAO), and **Dynamic Database Engine Manager** (live pre-flight inspection and hot switching between SQLite and PostgreSQL across 3 operational modes: preserve, clone, or clean-slate).
- **LLM Configuration (`pages/5_Configuration.py`):** Per-user configuration with Fernet encryption at rest, dynamic detection of local models, and timeout adjustment up to 180s.

### Backend Layered Architecture

```text
backend/src/
  controller/        HTTP exposition: FastAPI routes, validation, status codes
  service/           Business logic — decoupled from HTTP and SQL
  dao/               Data access: hand-crafted SQL with psycopg (no ORM)
  business_object/   Domain business entities
  utils/             Logging, environment variables, security utilities
```

The dependency flow is strictly unidirectional: `controller` → `service` → `dao`.

---

## Installation

Dependencies are managed using [uv](https://docs.astral.sh/uv/):

```bash
# Full installation (includes spaCy NER model ~570 MB)
uv sync --project backend --all-extras
uv sync --project frontend --all-extras

# Lightweight installation (omits the 570 MB spaCy NER model; Regex + LLM remain available)
# uv sync --project backend --extra dev
```

## Configuration & Database

```bash
cp .env.example .env
```

Then fill in the desired settings. **`.env` and `.db` files are never committed to version control (see `.gitignore`).**

### Database Modes & Dynamic Engine Switching
- **Autonomous SQLite Mode (default locally):** If `POSTGRES_HOST` is not set in `.env`, the application automatically runs on a local SQLite database (`data/anonymia.db`) without requiring external setup or Docker.
  - **Local Multi-Database Support & Strict Confinement:** SQLite database files are strictly confined to the `data/` directory (anti-Path Traversal CWE-22, rejecting `..`, path separators, Windows reserved names, and symlinks). Administrators can dynamically discover all `.db`, `.sqlite`, and `.sqlite3` files present in `data/` and create new databases directly from the interface.
  - **Clean Slate Guarantee:** Newly created SQLite databases are initialized with table schemas only (`init_db.sql`) without automatic demo seeding, ensuring that the **Setup Wizard** is immediately presented upon first connection.
- **PostgreSQL Mode (Production):** Configure the `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DATABASE`, and `POSTGRES_SCHEMA` variables in your `.env` to connect to a PostgreSQL instance.
- **Dynamic Hot-Switching (Admin Module):** Administrators can inspect, test, and switch between SQLite and PostgreSQL at runtime from the Administration interface without restarting the application:
  - **Network & SSRF Guardrails:** Host validation strictly forbids link-local cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`) and unroutable addresses.
  - **Pre-flight Inspection & Anti-Lockout Audit:** Probes connectivity, checks target table schemas, tallies existing records, and **audits account continuity** by verifying in read-only mode whether the current administrator's email exists on the target database (alerting immediately in case of lockout risk).
  - **Active Database Self-Protection & Centralized Reset:** When the currently active database is selected, self-cloning is blocked (CWE-662). The only authorized operation is full reset (with mandatory admin password confirmation, automated backup snapshot into `data/backups/`, session purge, and redirect to the Setup Wizard).
  - **Mode 1 (Preserve Target):** Connects to the target database as-is without overwriting existing data.
  - **Mode 2 (Clone Active to Target):** Generates an immediate backup snapshot of the active SQLite database (`data/backups/`), then streams data (users, configurations, and audit logs) in transactional chunks of 500 rows to the target database.
  - **Mode 3 (Clean Slate / Reset):** Wipes the target database schema to a pristine zero-account state, automatically invalidates sessions, and redirects the administrator to the Setup Wizard.
  - **Security Gate:** Destructive modes (2 and 3) strictly require administrator password confirmation before execution.

### Emergency Administrator Recovery CLI (Break-Glass)
For system administrators operating directly on the server or in local development who experience an accidental lockout (e.g. switching to a database created by a third party without knowing its administrator password), Anonymia provides an out-of-band CLI tool ([`scripts/manage_admin.py`](scripts/manage_admin.py)) with zero web exposure:

```bash
# List all accounts in the currently active database
uv run --project backend python scripts/manage_admin.py list

# Create an emergency administrator account
uv run --project backend python scripts/manage_admin.py create --email admin@ensai.fr --password "MyPass2026!" --prenom Admin --nom Backup

# Reset the password of an existing administrator account
uv run --project backend python scripts/manage_admin.py reset-password --email admin@anonymia.ensai.fr --password "NewPass2026!"
```

## Running the Application

In two separate terminals:

```bash
# Terminal 1: Backend API (FastAPI)
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs

# Terminal 2: Frontend Interface (Streamlit)
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8501
```

On first startup, the SQLite database is initialized automatically and the **Setup Wizard** guides you through creating the first administrator account. (An authenticated administrator can later reset the database via `POST http://localhost:5000/reset_database`.)

## API Documentation

The Anonymia REST API offers multiple tiers of documentation:
- **Comprehensive Technical Documentation:** [REST API Guide (`doc/api_documentation.md`)](doc/api_documentation.md) — route specifications, request/response schemas, PII catalog, prompt injection defenses, and code examples (`curl`, Python).
- **Interactive Swagger UI:** Accessible at `http://localhost:5000/docs` as soon as the backend is started (note: if using `.env.example`, set `ENABLE_DOCS=true` in `.env` to enable Swagger/ReDoc).
- **Alternative ReDoc Documentation:** Accessible at `http://localhost:5000/redoc`.

### On SSP Cloud (Onyxia)

Launch a **VSCode-python** service opening ports 5000 and 8000, then clone this repository and open the folder as the workspace root.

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
- **Interactive menu**: immediate selection of the benchmark (Instructor Corpus or REDACT), detection method (`regex`, `ner`, `llm`, or `hybrid`), and sovereign LLM model (auto-discovered from local Ollama or SSP Cloud).
- **Automatic persistence in `.env`**: the chosen model (e.g., `gemma4:e4b`, `qwen3-8-27b`) is automatically saved to the `LLM_MODEL` variable in your `.env` file and reused in subsequent runs.
- **Automated Markdown reports**: generated in `doc/rapport_benchmark_prof.md` and `doc/rapport_benchmark_redact.md` (comparative tables, F1/F2 scores, latency, degradation analysis).

### Direct Command-Line Execution (One-liners)
```bash
# 1. Evaluate the Instructor Corpus (68 short documents - recommended locally):
uv run --project backend python -m benchmarks --benchmark prof

# 2. Change the LLM model, save it to .env, and run in Hybrid mode:
uv run --project backend python -m benchmarks --benchmark prof --method hybrid --model gemma4:e4b

# 3. Evaluate in Regex-only mode (high speed, < 1s) or compare saved prof runs:
uv run --project backend python -m benchmarks.prof run --method regex
uv run --project backend python -m benchmarks.prof list
uv run --project backend python -m benchmarks.prof report

# 4. Evaluate the REDACT benchmark (sample of 40 FR documents):
uv run --project backend python -m benchmarks --benchmark redact --split sample

# 5. Evaluate the FULL REDACT corpus (543 FR documents) with LLM (incremental checkpoint + resume):
uv run --project backend python -m benchmarks.redact run --split full --method hybrid --workers 2

# 6. Compare all saved REDACT runs (methods & models) in doc/rapport_benchmark_redact.md:
uv run --project backend python -m benchmarks.redact list --split full
uv run --project backend python -m benchmarks.redact report --split full

# 7. Run with native model reasoning enabled (--reasoning-effort default, or low/medium/high) vs disabled (none, default in benchmarks):
uv run --project backend python -m benchmarks.prof run --method hybrid --reasoning-effort default
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --reasoning-effort default

# 8. Quickly test on a restricted sample (e.g., 2 documents in hybrid mode):
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --limit 2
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
uv run --project backend coverage run -m pytest -c backend/pyproject.toml backend/tests
uv run --project backend coverage report
uv run --project backend ruff check backend/src backend/tests
uv run --project backend bandit -r backend/src

# Frontend: linting and unit tests
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend pytest frontend/tests

# Report: automatically update test metrics in the README
uv run --project backend python scripts/update_readme_tests.py --run --clean
```

### Multi-Process Dual-Frontend System Test (Isolated Architecture Validation)

An automated, isolated, and reproducible system test verifies the complete client-server architecture with concurrent real processes:
- **1 Centralized Backend** (FastAPI / Uvicorn on dynamic port).
- **2 Distinct Real Frontends** (Streamlit on separate dynamic ports: `PORT_ADMIN` and `PORT_USER`).
- **Isolated SQLite Sandbox**: generated in an ephemeral temporary directory, leaving `data/anonymia.db` completely untouched.
- **Dynamic Onboarding via Setup Wizard**: initializes the first administrator dynamically (`admin.system@company.org`) then creates the user account (`collaborator.redaction@company.org`), ensuring zero hardcoded credentials.
- **5 Multi-Threaded Concurrent Phases**:
  1. Dynamic Setup Wizard onboarding & credential provisioning.
  2. Concurrent document redaction (User) & real-time audit log surveillance (Admin).
  3. Global local LLM reconfiguration (Admin) with non-blocking concurrent redaction (User).
  4. RBAC privilege segregation check (100% rejection on unauthorized user calls, 100% success for admin).
  5. Simultaneous HTTP responsiveness probes on both Streamlit frontend servers.
- **Strictly Offline & Zero LLM Dependency**: uses regex-based redaction and config endpoints, requiring no Ollama or cloud LLM inference.
- **Clean Teardown**: automatically terminates all process trees (`taskkill` / `SIGTERM`) and deletes the temporary sandbox.

To run this dedicated system test independently from the unit test suite:
```bash
python scripts/test_dual_frontend_system.py
```

Pipeline status can be viewed in the **Actions** tab of the GitHub repository. On every *push* to the main branch, the pipeline executes the full test suite and automatically updates the tables below.

<!-- TESTS_REPORT_START -->
## Test Execution and Coverage Report

> *Last automated update: **2026-11-26 at 10:59**.*

### 1. Summary by Directory

| Directory | Tests | Passed | Failed | Skipped | Success Rate | Code Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **backend** | 565 | **515** | 0 | 50 | **100%** | **89%** |
| **data** | 3 | **3** | 0 | 0 | **100%** | **100%** |
| **frontend** | 119 | **119** | 0 | 0 | **100%** | **91%** |
| **TOTAL** | **687** | **637** | **0** | **50** | **100%** | **89%** |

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
| `src/controller/admin_controller.py` | — | — | — | — | — | **83%** |
| `src/controller/auth_controller.py` | — | — | — | — | — | **99%** |
| `src/controller/dependencies.py` | — | — | — | — | — | **89%** |
| `src/controller/llm_config_controller.py` | — | — | — | — | — | **89%** |
| `src/controller/redaction_controller.py` | — | — | — | — | — | **96%** |
| `src/controller/redaction_stream_controller.py` | — | — | — | — | — | **89%** |
| `src/dao/audit_log_dao.py` | — | — | — | — | — | **96%** |
| `src/dao/db_connection.py` | — | — | — | — | — | **77%** |
| `src/dao/db_metadata_dao.py` | — | — | — | — | — | **89%** |
| `src/dao/session_dao.py` | — | — | — | — | — | **94%** |
| `src/dao/sqlite_adapter.py` | — | — | — | — | — | **85%** |
| `src/dao/user_dao.py` | — | — | — | — | — | **88%** |
| `src/dao/user_llm_config_dao.py` | — | — | — | — | — | **78%** |
| `src/main.py` | — | — | — | — | — | **91%** |
| `src/service/audit_service.py` | — | — | — | — | — | **100%** |
| `src/service/base_detector.py` | — | — | — | — | — | **90%** |
| `src/service/db_config_models.py` | — | — | — | — | — | **41%** |
| `src/service/db_config_service.py` | — | — | — | — | — | **74%** |
| `src/service/db_metadata_service.py` | — | — | — | — | — | **100%** |
| `src/service/db_migration_service.py` | — | — | — | — | — | **92%** |
| `src/service/detection_merger.py` | — | — | — | — | — | **96%** |
| `src/service/detection_service.py` | — | — | — | — | — | **93%** |
| `src/service/llm/injection_prefilter.py` | — | — | — | — | — | **100%** |
| `src/service/llm/llm_client.py` | — | — | — | — | — | **99%** |
| `src/service/llm/llm_client_pool.py` | — | — | — | — | — | **91%** |
| `src/service/llm/llm_detector.py` | — | — | — | — | — | **98%** |
| `src/service/llm/llm_direct_redactor.py` | — | — | — | — | — | **96%** |
| `src/service/llm/llm_judge.py` | — | — | — | — | — | **100%** |
| `src/service/llm/output_validator.py` | — | — | — | — | — | **100%** |
| `src/service/llm/system_prompt.py` | — | — | — | — | — | **100%** |
| `src/service/llm/url_validator.py` | — | — | — | — | — | **82%** |
| `src/service/ner_constants.py` | — | — | — | — | — | **100%** |
| `src/service/ner_detector.py` | — | — | — | — | — | **99%** |
| `src/service/ner_entity_mapper.py` | — | — | — | — | — | **100%** |
| `src/service/redaction_service.py` | — | — | — | — | — | **94%** |
| `src/service/regex_detector.py` | — | — | — | — | — | **97%** |
| `src/service/sanitization_helpers.py` | — | — | — | — | — | **91%** |
| `src/service/sqlite_file_manager.py` | — | — | — | — | — | **79%** |
| `src/service/user_service.py` | — | — | — | — | — | **70%** |
| `src/service/validators.py` | — | — | — | — | — | **77%** |
| `src/utils/crypto_utils.py` | — | — | — | — | — | **83%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **88%** |
| `src/utils/log_utils.py` | — | — | — | — | — | **94%** |
| `src/utils/reset_database.py` | — | — | — | — | — | **72%** |
| `src/utils/security.py` | — | — | — | — | — | **85%** |
| `src/utils/singleton.py` | — | — | — | — | — | **100%** |
| **📁 backend/tests/test_dao** | | | | | | |
| `test_audit_log_dao.py` | 3 | 3 | 0 | 0 | 100% | 96% (`audit_log_dao.py`) |
| `test_data_sql.py` | 3 | 3 | 0 | 0 | 100% | 89% (`data/*.sql`) |
| `test_db_connection.py` | 5 | 5 | 0 | 0 | 100% | 77% (`db_connection.py`) |
| `test_db_metadata_dao.py` | 3 | 3 | 0 | 0 | 100% | 89% (`db_metadata_dao.py`) |
| `test_postgres_db.py` | 1 | 0 | 0 | 1 *(live)* | N/A | — |
| `test_reset_database.py` | 2 | 2 | 0 | 0 | 100% | 72% (`reset_database.py`) |
| `test_user_dao.py` | 11 | 11 | 0 | 0 | 100% | 88% (`user_dao.py`) |
| `test_user_llm_config_dao.py` | 8 | 8 | 0 | 0 | 100% | 78% (`user_llm_config_dao.py`) |
| **📁 backend/tests/test_service** | | | | | | |
| `test_api_multi_user_llm_config.py` | 5 | 5 | 0 | 0 | 100% | — |
| `test_audit_service.py` | 4 | 4 | 0 | 0 | 100% | 100% (`audit_service.py`) |
| `test_auth_admin_api.py` | 28 | 28 | 0 | 0 | 100% | 99% (`auth_controller.py`) |
| `test_change_password.py` | 4 | 4 | 0 | 0 | 100% | — |
| `test_db_config_service.py` | 22 | 22 | 0 | 0 | 100% | 74% (`db_config_service.py`) |
| `test_db_migration_service.py` | 4 | 4 | 0 | 0 | 100% | 92% (`db_migration_service.py`) |
| `test_e2e_contract.py` | 1 | 1 | 0 | 0 | 100% | 100% (`Pipeline E2E (API Contract)`) |
| `test_e2e_full_chain.py` | 1 | 1 | 0 | 0 | 100% | — |
| `test_integration_pipeline.py` | 28 | 28 | 0 | 0 | 100% | 100% (`Pipeline API (global)`) |
| `test_manage_admin_cli.py` | 5 | 5 | 0 | 0 | 100% | — |
| `test_redaction_controller.py` | 3 | 3 | 0 | 0 | 100% | 96% (`redaction_controller.py`) |
| `test_redaction_stream_controller.py` | 5 | 5 | 0 | 0 | 100% | 89% (`redaction_stream_controller.py`) |
| `test_regex_detector_oop.py` | 6 | 6 | 0 | 0 | 100% | 77% (`validators.py`) |
| `test_user_llm_pool.py` | 3 | 3 | 0 | 0 | 100% | — |
| `test_user_service.py` | 12 | 12 | 0 | 0 | 100% | 70% (`user_service.py`) |
| **📁 backend/tests/test_service/tests_llm** | | | | | | |
| `test_adresse_postale.py` | 15 | 1 | 0 | 14 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_autre_identifiant.py` | 3 | 3 | 0 | 0 | 100% | — |
| `test_date_naissance.py` | 10 | 2 | 0 | 8 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_injection_prefilter.py` | 84 | 84 | 0 | 0 | 100% | 100% (`injection_prefilter.py`) |
| `test_llm_client.py` | 42 | 42 | 0 | 0 | 100% | 99% (`llm_client.py`) |
| `test_llm_detector.py` | 33 | 33 | 0 | 0 | 100% | 98% (`llm_detector.py`) |
| `test_llm_direct_redactor.py` | 7 | 7 | 0 | 0 | 100% | 96% (`llm_direct_redactor.py`) |
| `test_llm_judge.py` | 6 | 6 | 0 | 0 | 100% | 100% (`llm_judge.py`) |
| `test_nom_prenom.py` | 21 | 1 | 0 | 20 *(live)* | 100% | 98% (`llm_detector.py (live)`) |
| `test_output_validator.py` | 15 | 15 | 0 | 0 | 100% | 100% (`output_validator.py`) |
| `test_system_prompt.py` | 7 | 7 | 0 | 0 | 100% | 100% (`system_prompt.py`) |
| **📁 backend/tests/test_service/tests_ner** | | | | | | |
| `test_detection_service_ner.py` | 24 | 24 | 0 | 0 | 100% | — |
| `test_ner_detector.py` | 57 | 57 | 0 | 0 | 100% | 99% (`ner_detector.py`) |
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
| `test_url_profil.py` | 5 | 5 | 0 | 0 | 100% | 97% (`regex_detector.py`) |
| **📁 data (SQL scripts)** | | | | | | |
| `init_db.sql` | — | — | — | — | — | **100%** |
| `pop_db.sql` | — | — | — | — | — | **100%** |
| `pop_db_test.sql` | — | — | — | — | — | **100%** |
| **📁 frontend/src (source files)** | | | | | | |
| `src/app.py` | — | — | — | — | — | **96%** |
| `src/pages/1_Authentification.py` | — | — | — | — | — | **89%** |
| `src/pages/2_Caviardage.py` | — | — | — | — | — | **77%** |
| `src/pages/3_Historique_Audit.py` | — | — | — | — | — | **95%** |
| `src/pages/4_Administration.py` | — | — | — | — | — | **98%** |
| `src/pages/5_Configuration.py` | — | — | — | — | — | **90%** |
| `src/utils/admin_db_ui.py` | — | — | — | — | — | **84%** |
| `src/utils/api_client.py` | — | — | — | — | — | **96%** |
| `src/utils/auth_guard.py` | — | — | — | — | — | **91%** |
| `src/utils/caviardage_results.py` | — | — | — | — | — | **96%** |
| `src/utils/caviardage_stream_ui.py` | — | — | — | — | — | **95%** |
| `src/utils/caviardage_styles.py` | — | — | — | — | — | **83%** |
| `src/utils/env_variables.py` | — | — | — | — | — | **100%** |
| `src/utils/log_init.py` | — | — | — | — | — | **100%** |
| **📁 frontend/tests** | | | | | | |
| `test_api_client.py` | 14 | 14 | 0 | 0 | 100% | 96% (`api_client.py`) |
| `test_app.py` | 9 | 9 | 0 | 0 | 100% | 96% (`app.py`) |
| `test_auth_guard.py` | 11 | 11 | 0 | 0 | 100% | 91% (`auth_guard.py`) |
| `test_caviardage_detector_highlight.py` | 4 | 4 | 0 | 0 | 100% | — |
| `test_env_variables.py` | 4 | 4 | 0 | 0 | 100% | 88% (`env_variables.py`) |
| `test_log_init.py` | 4 | 4 | 0 | 0 | 100% | 100% (`log_init.py`) |
| `test_pages_admin.py` | 19 | 19 | 0 | 0 | 100% | 98% (`4_Administration.py`) |
| `test_pages_audit.py` | 14 | 14 | 0 | 0 | 100% | 95% (`3_Historique_Audit.py`) |
| `test_pages_auth.py` | 13 | 13 | 0 | 0 | 100% | 89% (`1_Authentification.py`) |
| `test_pages_caviardage.py` | 16 | 16 | 0 | 0 | 100% | 77% (`2_Caviardage.py`) |
| `test_pages_config.py` | 11 | 11 | 0 | 0 | 100% | 90% (`5_Configuration.py`) |
<!-- TESTS_REPORT_END -->
