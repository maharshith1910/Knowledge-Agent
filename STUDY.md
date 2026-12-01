# Project Study Notes (`ps-knowledge-agent`)

This file is updated after every prompt so you can follow **what was built**, **why it was designed that way**, and **how the pieces connect**.

---

## Prompt 1 — Project Rules & Blueprint (`AGENTS.md`)

### What We Did
- Created [`AGENTS.md`](AGENTS.md) at the repository root defining the project goal (an agentic RAG assistant for the fictional **NorthStar Rev** Professional Services team), coding standards, testing constraints, and the target folder layout.

### Key Concepts Learned
- **Two complementary knowledge sources**:
  1. **Unstructured knowledge** (markdown playbooks/runbooks) → searched semantically via embeddings + vector database (`ChromaDB`).
  2. **Structured knowledge** (customers, implementations, tickets, BI reports) → queried precisely via read-only SQL against `SQLite`.
- **Offline testability**: Tests must never require paid API keys or real company data, which is why we separate interfaces (`llm.py`, `config.py`) so `FakeLLM` and `FakeEmbedder` can stand in during tests.

---

## Prompt 2 — Repository Scaffolding & `config.py`

### What We Did
- Scaffolded the full layout:
  - `src/psagent/` (`__init__.py`, `config.py`, `llm.py`, `ingest.py`, `retriever.py`, `sql_tool.py`, `tools.py`, `agent.py`, `mcp_server.py`)
  - `app/streamlit_app.py`, `scripts/make_mock_data.py`, `eval/{questions.json, run_eval.py}`, `tests/`, `.github/workflows/ci.yml`, `Dockerfile`, `README.md`
- Added `.gitignore`, `.env.example`, `requirements.txt` (pinned versions), and `pyproject.toml` (Ruff + Pytest settings).
- Implemented `Settings` and `load_settings()` in `src/psagent/config.py`, plus `tests/test_config.py`.

### Why It Was Built That Way
- **`@dataclass(frozen=True)`**: Makes `Settings` immutable so no tool or agent step can accidentally mutate configuration mid-run.
- **`load_settings()` function instead of import-time `os.getenv()`**: Importing a module should not fail or lock in environment variables before tests can use `monkeypatch` or temporary `.env` files.
- **`pythonpath = ["src", "."]` in `pyproject.toml`**: Lets `pytest` import `psagent.*` and `scripts.*` cleanly without manual `PYTHONPATH` hacks.

---

## Prompt 3 — Mock Data Generator (`scripts/make_mock_data.py`)

### What We Did
- Built `scripts/make_mock_data.py` and executed it to generate:
  - **14 markdown docs** (302–443 words each) in `data/docs/` covering:
    - ERP file-based (`NSR-FILE-*`) and API-based (`NSR-API-*`) data exchange runbooks
    - ERP connector error codes (`ERP-1004`, `ERP-2012`, `ERP-3045`, `ERP-4099`, `ERP-5018`)
    - Customer onboarding checklist (Phases 0–4 and 14-day Hypercare)
    - Playwright test automation & Test Data Management (TDM) guidelines
    - Cognos-to-Looker migration guide (`$0.01` / `0.01%` dual-run tolerance, 90-day inactivity rule)
    - SQL style guide, incident escalation policy (SEV-1 to SEV-4 SLAs), PS FAQ, GTN reconciliation, UAT/cutover, tier SLA matrix, and security/RBAC provisioning
  - **SQLite database** at `data/ps.db` with 4 relational tables:
    - `customers` (30 rows): `id, name, region, tier`
    - `implementations` (40 rows): `id, customer_id, status, erp_system, go_live_date, owner`
    - `tickets` (200 rows): `id, customer_id, category, severity, status, opened_at, resolved_at`
    - `reports` (60 rows): `id, name, platform, owner, last_used, duplicate_of` (30 Looker + 30 Cognos, with 15 Cognos reports referencing a Looker `duplicate_of` ID)
- Added `tests/test_make_mock_data.py` to test determinism (`seed=42`), word count bounds (300–600), SQLite row counts, and Cognos-to-Looker `duplicate_of` joins.

### Key Concepts Learned
- **Deterministic seeding (`random.Random(42)`)**: Using a local `Random` instance with a fixed seed ensures everyone on the team gets the exact same mock docs and database rows on every run.
- **Idempotent schema creation (`DROP TABLE IF EXISTS ...`)**: Dropping child tables before parent tables (respecting `PRAGMA foreign_keys = ON`) prevents duplicate rows or foreign-key errors when re-running the script.
- **Self-referencing foreign key (`reports.duplicate_of`)**: Storing `duplicate_of INTEGER REFERENCES reports(id)` lets SQL join a Cognos report directly to its Looker replacement in one query:
  ```sql
  SELECT c.name AS cognos_report, l.name AS looker_report
  FROM reports AS c
  INNER JOIN reports AS l ON c.duplicate_of = l.id;
  ```
- **Why docs are 300–600 words with concrete facts**: Small, fact-dense documents (with specific error codes like `NSR-API-429` and SLAs like `15 minutes`) give us clear ground truth when testing vector chunking and citation accuracy later.
