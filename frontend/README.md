# Frontend — Anonymia Graphical Interface

Web user interface built with [Streamlit](https://streamlit.io/) for the **Anonymia** application, dedicated to personal identifiable information (PII) anonymization and redaction. It exclusively communicates with the FastAPI backend REST API.

## Running the Frontend

From the repository root:

```bash
uv sync --project frontend --all-extras
cd frontend
uv run --project . streamlit run src/app.py
```

The web interface will be accessible by default at [http://localhost:8501](http://localhost:8501) (or [http://localhost:8000](http://localhost:8000) when overridden on SSP Cloud / Onyxia).

---

## Application Architecture

| Component | Role |
| --- | --- |
| `src/app.py` | Home dashboard, backend service connectivity status, and quick navigation |
| `src/pages/1_Authentification.py` | Login, account creation, password change, and test demo profiles (RBAC) |
| `src/pages/2_Caviardage.py` | Direct input or `.txt` upload, detection engine selection (Regex / Hybrid LLM / Direct LLM without PII), redaction strategy (Masking / Pseudonymization), prompt injection alerts, preview, and download |
| `src/pages/3_Historique_Audit.py` | Traceability and audit log without raw text or PII (accessible to supervisors and administrators) |
| `src/pages/4_Administration.py` | Account management (soft-delete `actif = false`), role permissions, active sessions, and Dynamic Database Engine Manager |
| `src/pages/5_Configuration.py` | Sovereign LLM provider setup (local Ollama or SSPCloud API) with latency measurement |
| `src/utils/admin_db_ui.py` | UI components for the Dynamic Database Engine Manager tab (inspection, hot-switching, reset) |
| `src/utils/api_client.py` | Centralized HTTP client (header management, `X-Auth-Token` handling, SSE streaming, and timeouts) |
| `src/utils/auth_guard.py` | Role-based access control (`check_authentication`), session state, and dynamic sidebar |
| `src/utils/caviardage_results.py` | Visual before/after diff rendering, entity highlights, and redacted document export |
| `src/utils/caviardage_stream_ui.py` | SSE streaming execution and live 4-step progress rendering for redaction |
| `src/utils/caviardage_styles.py` | Detection method definitions and entity badge styling helpers |
| `src/utils/log_init.py` | Dedicated rotating file logger per page |
| `src/utils/env_variables.py` | Environment variable loader (`BACKEND_URL`, `BACKEND_TIMEOUT`) |

> [!IMPORTANT]
> In accordance with Anonymia's privacy-by-design principles, the frontend **never communicates directly with the database** and retains no plaintext or unmasked PII in its state.

---

## Role Management and Access Control (RBAC)

The application enforces four tiers of access:
1. **Unauthenticated Visitor:** Access restricted to the Home and Authentication pages.
2. **Standard User:** Access to text document redaction and personal password change.
3. **Supervisor:** Standard user rights + inspection of the audit trail and anonymized metadata.
4. **Administrator:** Supervisor rights + full account management, role assignment, and model configuration.

---

## 3-Layer Security Mechanism (Frontend Side)

- **Red Anti-Injection Alert:** If a submitted document contains a prompt injection attempt, a prominent red visual banner is displayed and processing is safely aborted.
- **Degraded Mode (Orange Alert):** If the LLM is unavailable or times out, the interface warns the user of the automatic fallback to the Regex detector to ensure uninterrupted business continuity.

---

## Code Quality and Tests

```bash
# Code linting and formatting check with Ruff
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend ruff format --check frontend/src frontend/tests

# Run unit tests
uv run --project frontend pytest -c frontend/pyproject.toml frontend/tests
```
