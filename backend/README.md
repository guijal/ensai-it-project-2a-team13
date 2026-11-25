# Backend — API

Layered REST API built with [FastAPI](https://fastapi.tiangolo.com/).

## Running the Backend

Commands to execute from the repository root:

```bash
uv sync --project backend --all-extras          # --all-extras includes development dependencies
uv run --project backend python backend/src/main.py
```

The interactive documentation is then available at `/docs` (Swagger UI) and `/redoc` (ReDoc).

On first startup, the SQLite database is initialized automatically (and an authenticated administrator can reset it via `POST /reset_database`).

## API Documentation

Comprehensive and detailed technical documentation for the API is available at:
👉 **[`doc/api_documentation.md`](../doc/api_documentation.md)**

It details:
* Specifications for all endpoints (`/api/v1/sanitize`, `/api/v1/config/llm`, `/health`, etc.).
* Exact JSON request and response formats with real-world examples.
* The full catalog of supported PII types (regular expressions and sovereign LLMs).
* The 3-layer prompt injection defense system and automated degraded mode fallback.
* Ready-to-use integration code examples in `curl` and Python (`requests`, `httpx`).

## Architecture

**Layered architecture** separating concerns across decoupled modules:

| Layer | Directory | Main Modules | Role |
| --- | --- | --- | --- |
| Controller | `src/controller/` | `redaction_controller.py`, `auth_controller.py`, `admin_controller.py` | Handles HTTP requests, input validation, and HTTP response codes |
| Service | `src/service/` | `redaction_service.py`, `detection_service.py`, `regex_detector.py`, `user_service.py`, `audit_service.py` | Business logic — completely decoupled from HTTP and SQL |
| DAO | `src/dao/` | `db_connection.py`, `sqlite_adapter.py`, `user_dao.py`, `audit_log_dao.py`, `db_metadata_dao.py` | Data access, transaction management, hand-crafted SQL queries |
| Business Object | `src/business_object/` | `user.py`, `document.py`, `pii_entity.py`, `pii_type.py`, `audit_log.py` | Domain entities, free from external technical dependencies |
| API Schemas | `src/controller/` | Pydantic models (`SanitizeRequest`, `LoginRequest`, etc.) | Typed data-transfer contract with the frontend |

The dependency flow is strictly unidirectional: `controller` → `service` → `dao`. A lower layer never calls the layer above it.

```mermaid
sequenceDiagram
    participant Client
    participant Router as main (router)
    participant Controller
    participant Service
    participant DAO
    participant DB as PostgreSQL / SQLite

    Client->>Router: GET /resource/1
    Router->>Controller: matched route
    Controller->>Service: business service call
    Service->>DAO: read request
    DAO->>DB: SELECT ...
    DB-->>DAO: row (or empty)
    DAO-->>Service: domain object (or None)
    Service-->>Controller: domain object (or None)
    Controller-->>Client: 200 OK + JSON, or 404
```

## Database & Persistence

The application supports a dual-persistence architecture handled transparently by [`DBConnection`](src/dao/db_connection.py):

1. **PostgreSQL (Production / Containerized Mode):**
   - Automatically selected when the `POSTGRES_HOST` environment variable is defined and reachable.
   - Used by default in the Docker configuration (`docker compose up -d`).
   - Configured via `.env`: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DATABASE`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SCHEMA`.
2. **SQLite (Autonomous / Local Development Mode without Docker):**
   - If `POSTGRES_HOST` is unset or PostgreSQL is unreachable, the application silently falls back to a local SQLite database (`data/anonymia.db`).
   - This file is automatically created, initialized, and populated without manual setup (excluded from Git tracking).
   - A transparent adapter (`SQLiteConnectionAdapter`) ensures PostgreSQL SQL dialect statements execute identically on SQLite.

### Database Initialization and Reset
To reset the schema and seed sample demonstration data:
- Via the API: call `POST /reset_database` (authenticated administrator)
- Source SQL scripts are located in the `data/` directory:
  - `data/init_db.sql`: idempotent creation of the `utilisateur`, `configuration_llm_utilisateur`, `audit_log`, and `session_utilisateur` tables.
  - `data/pop_db.sql`: initial user accounts and demonstration data.
  - `data/pop_db_test.sql`: lightweight dataset dedicated to unit and integration testing.

## LLM-Based Detection

The `service/llm/` package detects entities without fixed formats (names, addresses, cities, job titles, employers…) and hardens the pipeline against prompt injection attacks:

| Class | File | Role |
| --- | --- | --- |
| `LlmDetector` | `llm_detector.py` | Implements `PiiDetector`: calls the model and locates detected spans in the source text |
| `LlmClient` | `llm_client.py` | OpenAI-compatible HTTP client (Ollama or SSPCloud API) |
| `SystemPrompt` | `system_prompt.py` | Strict system prompt enforcing a constrained JSON output schema |
| `InjectionPrefilter` | `injection_prefilter.py` | Detects known prompt injection signatures and evasion patterns |
| `OutputValidator` | `output_validator.py` | Rejects hallucinated entities inconsistent with the source text |
| `LlmDirectRedactor` | `llm_direct_redactor.py` | Performs direct single-pass document redaction without intermediate PII extraction (FO2) |

The LLM never generates character offsets directly: it quotes exact substrings from the document, and the detector maps those quotes back to their precise coordinates. Any unmatched quote is treated as a hallucination and rejected.

`detect()` is synchronous, conforming to the `PiiDetector` interface. The service layer executes it in a worker thread, keeping the async event loop responsive and allowing parallel execution:

```python
await asyncio.gather(*(asyncio.to_thread(d.detect, text) for d in detectors))
```

If the LLM endpoint is unreachable, `is_available()` returns `False` and `detect()` raises an `LlmError` rather than returning an empty list: the service layer then seamlessly continues with regular expression detectors alone.

**Configuration**: `LLM_*` variables in `.env` (see `.env.example`). With default configuration, the detector targets a local Ollama instance:

```bash
ollama pull gemma4:e4b      # then ollama serve if the daemon is not running
```

**Testing**: Unit tests mock the LLM client and require no running model. Real-model live integration tests are disabled by default; to run them:

```bash
LLM_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_llm
```

## Named Entity Recognition Detection (NER - FO1)

`service/ner_detector.py` is the third detector implementing the `PiiDetector` interface. It relies on spaCy's `fr_core_news_lg` model, running locally without external services in just a few milliseconds per document. It provides exact character spans directly.

The model uses four standard entity tags, which the detector maps to the application's PII types:

| Tag | Generated PII Types | Rule |
| --- | --- | --- |
| `PER` | `PRENOM`, `NOM` | Tokenized into given and family names; handles uppercase surnames and particles (`DUPONT Jean`, `de La Fontaine`); filters out honorifics and courtesy formulas |
| `LOC` | `VILLE`, `ADRESSE_POSTALE` | Identifies street addresses following postal codes; merges contiguous street numbers, thoroughfares, postal codes, and city names |
| `ORG` | `ENTREPRISE`, `ASSOCIATION` | Tagged as association when preceding keywords indicate it (`l'association…`, `le club…`) |
| `MISC` | `ASSOCIATION` | Retained exclusively for association and non-profit names |

The NER model does not output per-entity probabilities: confidence is derived from its benchmark precision per label (0.91 for `PER`, 0.84 for `LOC`, 0.79 for `ORG`). Entities are then validated through the same `OutputValidator` applied to LLM outputs.

`DetectionService` only invokes NER if provided with the detector instance, as configured in `redaction_controller.py`. The `hybrid` method runs all three detectors: NER complements the LLM and acts as a relay if the LLM is unavailable. The `ner` method runs regex and NER without calling the LLM. If the model is not loaded, `is_available()` returns `False`: under `hybrid`, detection proceeds without NER; under `ner`, it falls back to degraded mode using regexes alone.

**Installation**: spaCy and the model (~570 MB) are packaged in the backend `ner` extra, included in `--all-extras`. The model loads lazily upon first detection:

```bash
uv sync --project backend --all-extras      # or --extra dev to omit NER
```

**Testing**: Unit tests mock the spaCy pipeline. Scenarios testing the real model are disabled by default; to run them:

```bash
NER_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_ner
```

## Configuration Files

Identical in structure across `backend/` and `frontend/`:

| File | Role |
| --- | --- |
| `logging_config.yml` | Logging configuration and handlers |
| `pyproject.toml` | Project metadata, build settings, and dependencies |
| `uv.lock` | Exact dependency lockfile for deterministic builds |
| `__init__.py` | Marks directories as Python packages |

## Logging

Logs are written to `backend/logs/` following the format configured in `logging_config.yml`.

A `@log` decorator is available in `utils/log_utils.py`: placed on a service or DAO method, it automatically logs entry parameters and exit values, facilitating data traceability.

## Testing

DAO tests run on a **dedicated isolated schema** (`project_test_dao`), seeded from `data/pop_db_test.sql`, ensuring that production or development data is never modified.

```bash
uv run --project backend pytest -c backend/pyproject.toml backend/tests -v
uv run --project backend coverage run -m pytest -c backend/pyproject.toml backend/tests
uv run --project backend coverage report -m
uv run --project backend coverage html          # HTML report in coverage_report/index.html
```

## Code Quality

Format-on-save via [Ruff](https://docs.astral.sh/ruff/) is enabled by default in the workspace settings (see `.vscode/settings.json`). To run checks manually:

```bash
uv run --project backend ruff format backend/
uv run --project backend ruff check --fix backend/
uv run --project backend bandit -r backend/src     # security vulnerability analysis
```

These checks are automatically validated by Continuous Integration on every *push*.
