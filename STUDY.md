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

---

## Prompt 4 — Vector Ingestion & Retrieval (`src/psagent/ingest.py` & `retriever.py`)

### How It Works From the Foundation

1. **Configuration (`src/psagent/config.py`)**:
   - Added `collection_name` (`"ps_docs"`), `chunk_size` (`500`), and `chunk_overlap` (`50`) to the frozen `Settings` dataclass so chunking and ChromaDB collection settings come from `.env` with safe defaults.

2. **Chunking (`chunk_text` & `load_markdown_chunks` in `ingest.py`)**:
   - Every `.md` file in `data/docs/` is read in sorted filename order and split into whitespace-token windows of size `chunk_size` (default `500`) advancing by `step = chunk_size - overlap` (default `450`).
   - **Why overlapping windows?** If a key answer sits right near token 500, a `50`-token overlap ensures neither chunk cuts the sentence in half without context.
   - Each chunk carries metadata: `source` (the `.md` filename, e.g. `02_erp_api_based_exchange_runbook.md`) and `chunk_index` (`0, 1, ...`), plus a deterministic ID `f"{source}::chunk_{chunk_index}"`.

3. **Two Swappable Embedders Behind One Protocol (`Embedder`)**:
   - **`LocalEmbedder` (`EMBEDDER=local`)**: Lazy-imports `sentence_transformers.SentenceTransformer("all-MiniLM-L6-v2")` and produces normalized 384-dim semantic vectors. Lazy import means tests using `FakeEmbedder` never pay PyTorch startup time.
   - **`FakeEmbedder` (`EMBEDDER=fake`)**: Uses deterministic SHA-256 **feature hashing** over words and hyphenated codes (like `nsr-api-429`, `erp-2012`, `sev-1`) into a 256-dim L2-normalized vector. Because shared words land in the same hashed buckets, `FakeEmbedder` preserves real keyword similarity completely offline with zero model downloads!

4. **Idempotent Persistent Storage in ChromaDB (`chroma_db/`)**:
   - `get_chroma_collection()` opens `chromadb.PersistentClient(path=...)` with `metadata={"hnsw:space": "cosine"}`.
   - `ingest_docs()` computes all current `chunk_id`s, deletes any stale IDs left over from deleted files or changed `chunk_size`, and calls `collection.upsert(...)`. Re-running `python -m psagent.ingest` produces zero duplicates.

5. **Query-Time Retrieval (`retriever.search(query, k)`)**:
   - Embeds the user's question with the active embedder, clamps `n_results = min(k, collection.count())` so small collections never fail, queries ChromaDB, and converts cosine distance into similarity (`similarity = 1.0 - distance`).
   - Returns `list[RetrievedChunk(text, source, chunk_index, similarity)]` sorted highest similarity first.
   - Both modules provide CLIs:
     - `python -m psagent.ingest`
     - `python -m psagent.retriever "your question"`

### How We Plan to Connect the Next Pieces

- **Next — Structured SQL Tool (`sql_tool.py`)**: Right alongside `retriever.search` (for unstructured `.md` playbooks), we will build a read-only SQLite query tool for `data/ps.db` (`customers`, `implementations`, `tickets`, `reports`) that rejects any non-`SELECT`/`WITH` statements and exposes the database schema to the agent.
- **Swappable LLM Interface (`llm.py`)**: A small provider abstraction (supporting Gemini via `google-genai` and an offline `FakeLLM` for tests) capable of returning either a tool call or a final cited response.
- **Tool Registry & Agent Loop (`tools.py` + `agent.py`)**: Will register both `search_docs` (calling `retriever.search`) and `query_sql` (calling `sql_tool`), allowing the LLM to call multiple tools in sequence (e.g., look up a customer's `erp_system` in SQLite, then look up that ERP's error runbook in ChromaDB) and synthesize an answer with `[source]` and SQL citations.

---

## Prompt 5 — Fixing CI `ruff` Line-Length Errors (`E501`) & Pushing

### What Happened
- GitHub Actions (`lint-and-test`) failed on `ruff check .` with two `E501 Line too long (> 100)` errors in `scripts/make_mock_data.py`:
  1. Line 328 (102 chars) inside the Playwright markdown string.
  2. Line 795 (101 chars) in `_seed_implementations()`.
- We scanned all `.py` files in the repository, wrapped both lines under 100 characters, re-ran `scripts/make_mock_data.py` to keep `data/docs/` in sync, and pushed the fix alongside the `ingest.py` / `retriever.py` work so CI passes cleanly.

---

## Prompt 6 — Read-Only SQLite Tool (`src/psagent/sql_tool.py`)

### How It Works From the Foundation

1. **Schema Discovery (`describe_schema()`)**:
   - Opens `data/ps.db` in read-only URI mode (`file:///...?mode=ro`), lists all non-system tables from `sqlite_master`, inspects column definitions via `PRAGMA table_info`, and fetches **2 sample rows** per table.
   - Formats the schema as clean text (`Table`, `Columns`, `Sample rows`) so the LLM knows exact table/column names and value formats (such as `'SAP S/4HANA'` or `'SEV-1'`) before writing SQL.

2. **Defense-in-Depth Guardrails in `run_select(sql)`**:
   Because an LLM generates SQL dynamically, we never trust a single check—we stack **four layers of protection**:
   - **Layer 1 — Lexical Scanner & Quote Masking (`_scan_and_mask_sql` + `validate_select_sql`)**:
     - Rejects `--` line comments, `/* ... */` block comments, and unterminated quotes so attackers cannot hide a second statement or bypass keyword checks with `SEL/**/ECT`.
     - Rejects embedded semicolons (`;` chaining like `SELECT 1; DROP TABLE customers`), allowing at most one trailing `;`.
     - Requires the statement to start directly with `SELECT` and rejects DDL/DML/control keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `ATTACH`, `PRAGMA`, etc.) outside quoted string literals.
   - **Layer 2 — OS Read-Only Connection (`?mode=ro`)**:
     - Opens SQLite via `db_path.resolve().as_uri() + "?mode=ro"`, so SQLite refuses writes at the file-handle level.
   - **Layer 3 — C-Level SQLite Authorizer (`conn.set_authorizer`)**:
     - Intercepts SQLite's own parser before execution and allows only `SQLITE_SELECT`, `SQLITE_READ`, and safe `SQLITE_FUNCTION` actions.
   - **Layer 4 — Row Limit (`LIMIT 100`) & Execution Timeout**:
     - Wraps the validated query as `SELECT * FROM (<cleaned_sql>) AS _ps_subquery LIMIT 101`, returning at most `100` rows while accurately flagging `truncated=True` if row 101 exists.
     - Attaches `conn.set_progress_handler(...)` checked every 10,000 SQLite VM steps so expensive cross-joins abort within `timeout_seconds` (default `5.0s`).

3. **LLM-Friendly Error Recovery (`SqlResult`)**:
   - Instead of crashing with Python tracebacks, `run_select` returns `SqlResult(columns, rows, error, truncated)`. Syntax errors, missing columns, rejected keywords, or timeouts return readable `error` text (e.g., suggesting `describe_schema()`) so the agent can fix its query on the next turn.

### How We Plan to Connect the Next Pieces

- **Next — Swappable LLM Interface (`llm.py`)**: Define a small `LLMProvider` interface returning either text or tool calls, backed by Gemini (`google-genai`) for real runs and a deterministic `FakeLLM` for offline tests.
- **Tool Wiring (`tools.py`) & Agent Loop (`agent.py`)**: Expose `search_docs` (`retriever.search`), `describe_db_schema` (`sql_tool.describe_schema`), and `run_sql` (`sql_tool.run_select`) so the agent can inspect schema, run SQL, search markdown runbooks, and cite both sources in one answer.

---

## Prompt 7 — LLM Interface, Tool Registry, and Explicit Agent Loop (`llm.py`, `tools.py`, `agent.py`)

### How It Works From the Foundation

1. **Swappable LLM Provider (`src/psagent/llm.py`)**:
   - Defines provider-neutral dataclasses (`ToolSpec`, `ToolCall`, `LLMResponse`) and a tiny `LLMProvider` protocol with one method: `generate(system_prompt, messages, tools) -> LLMResponse`.
   - **`GeminiLLM`**: Calls `google-genai` with `AutomaticFunctionCallingConfig(disable=True)` so the SDK never hides or auto-runs tool calls behind our back.
   - **`FakeLLM`**: Plays back a scripted sequence of `LLMResponse`s and records every call (`system_prompt`, `messages`, `tools`) so tests verify the exact agent loop offline with zero API keys.

2. **Canonical Tool Definitions (`src/psagent/tools.py`)**:
   - Exposes three tools with JSON Schemas and plain-text outputs:
     - `search_docs(query, k=4)` → calls `retriever.search()` and formats each hit with `[source: filename]`.
     - `describe_database()` → calls `sql_tool.describe_schema()` to return tables, columns, and 2 sample rows each.
     - `run_sql(sql)` → calls `sql_tool.run_select()` and returns formatted rows or a self-correction error hint.
   - `execute_tool()` catches unknown tool names or bad arguments and returns readable strings rather than crashing the loop.

3. **Explicit Agent Loop (`src/psagent/agent.py`)**:
   - Runs `for step_num in range(1, MAX_STEPS + 1)` (`MAX_STEPS = 6`):
     1. Sends `SYSTEM_PROMPT`, conversation `messages`, and the 3 `ToolSpec`s to `LLMProvider.generate()`.
     2. If `response.tool_calls` is empty, returns `AgentResult(final_answer, trace, steps_used, stopped_reason="completed")`.
     3. Otherwise, executes each tool call, records an `AgentStep(step, tool_name, arguments, result_preview)` in `trace`, appends both the assistant tool-call message and tool outputs to `messages`, and loops.
     4. Stops cleanly with `stopped_reason="max_steps"` if step 6 finishes without a final answer.
   - Provides a CLI: `python -m psagent.agent "question"`.

### How We Plan to Connect the Next Pieces

- **Next — MCP Server (`mcp_server.py`)**: Reuse the exact same functions from `tools.py` / `retriever.py` / `sql_tool.py` to expose NorthStar Rev's doc search and read-only SQL tools over the Model Context Protocol (`mcp`).
- **UI & Evaluation (`app/streamlit_app.py`, `eval/run_eval.py`)**: Connect Streamlit to `run_agent()` so users can ask questions and expand the `AgentStep` trace in the UI, and run `eval/questions.json` to score tool selection, SQL accuracy, and citation faithfulness.

---

## Prompt 8 — Evaluation Benchmark (`eval/questions.json` & `eval/run_eval.py`)

### How It Works From the Foundation

1. **Ground-Truth Question Set (`eval/questions.json`)**:
   - Contains **15 curated questions** verified directly against the generated `data/docs/*.md` files and `data/ps.db` (`seed=42`):
     - **5 docs-only (`D1`–`D5`)**: Error codes (`NSR-FILE-204`, `NSR-API-429`), SEV-1 SLAs, Cognos-to-Looker tolerances, and Playwright flake rules.
     - **5 SQL-only (`S1`–`S5`)**: Exact counts and lists (`Enterprise=12`, `Strategic=8`, `Growth=10`, `15` duplicate Cognos reports, `Open SEV-1` customers, `Hypercare=9` / `Live=9`).
     - **3 two-tool (`B1`–`B3`)**: Require querying `data/ps.db` first (e.g., Vanguard MedTech's tier or Aurelia Pharma's ERP) and then looking up policy/remediation in markdown docs.
     - **2 unanswerable (`U1`–`U2`)**: Out-of-scope questions (stock price, Boston Wi-Fi password) where the agent must refuse instead of hallucinating.

2. **Full Tool Output Capture (`AgentStep.raw_output`)**:
   - `AgentStep.result_preview` truncates tool text to 160 characters for terminal display, which would hide lower-ranked chunks (`k=4`) during evaluation.
   - Adding `raw_output: str = ""` to `AgentStep` lets `run_eval.py` check whether `expected_source` truly appeared in any chunk returned by `search_docs`.

3. **Five Evaluation Metrics (`eval/run_eval.py`)**:
   - **Tool-routing accuracy**: Did the agent invoke the expected tools without cross-calling the wrong source (e.g., calling `run_sql` on a docs-only question)?
   - **Retrieval hit rate**: For questions with an `expected_source`, was that filename retrieved by `search_docs`?
   - **Keyword match rate**: Did the final answer include all ground-truth `expected_keywords`?
   - **Refusal correctness**: For `unanswerable` questions, did the answer explicitly state that the information is unavailable?
   - **Average steps**: Mean `steps_used` across evaluated questions.
   - Prints a Markdown table to stdout, saves it to `eval/results.md`, and supports `--limit N` for fast spot-checks.

### How We Plan to Connect the Next Pieces

- **Next — MCP Server (`src/psagent/mcp_server.py`)**: Expose `search_docs`, `describe_database`, and `run_sql` as Model Context Protocol tools so external AI clients can use the same verified backend.
- **Streamlit Web UI (`app/streamlit_app.py`)**: Interactive chat interface calling `run_agent()`, displaying `[source: filename]` citations, expandable SQL queries, and step-by-step tool traces.

---

## Prompt 9 — Streamlit Chat Interface (`app/streamlit_app.py`)

### How It Works From the Foundation

1. **Path & Import Safety**:
   - Adds `src/` to `sys.path` if not already present so `streamlit run app/streamlit_app.py` works immediately without requiring `PYTHONPATH=src`.
   - Wraps UI rendering inside `main()` guarded by `if __name__ == "__main__":` so importing `app.streamlit_app` in unit tests never executes Streamlit page state.

2. **Transparent Agent Reasoning (`_render_trace`)**:
   - Every assistant reply is stored in `st.session_state["messages"]` together with its `AgentStep` trace, `steps_used`, and `stopped_reason`.
   - For each answer (including previous turns in chat history), an expandable **"Agent trace"** section lists every tool call (`search_docs`, `describe_database`, `run_sql`), formatted JSON arguments, and the `result_preview` so users can watch the agent decide.

3. **Sidebar Controls (`_render_sidebar`)**:
   - **Fictional-data disclaimer**: Clearly states that all NorthStar Rev playbooks and operational records are 100% synthetic mock data.
   - **Re-run ingestion button**: Invokes `ingest_docs(settings=settings)` inside a spinner and reports indexed file/chunk counts.
   - **Example questions**: One-click buttons covering docs-only, SQL-only, and two-tool prompts.

4. **Friendly Error Handling (`format_friendly_error`)**:
   - Catches missing `GEMINI_API_KEY`, rate-limit (`429` / quota), authentication (`401`/`403`), and missing ChromaDB/SQLite errors and displays clean, actionable guidance in `st.error(...)` instead of raw Python tracebacks.

### How We Plan to Connect the Next Pieces

- **Next — MCP Server (`src/psagent/mcp_server.py`)**: Expose `search_docs`, `describe_database`, and `run_sql` over the Model Context Protocol (`mcp`) so external IDEs and desktop clients can invoke NorthStar Rev tools directly.
- **Final Polish (`README.md` & CI)**: Document full setup, ingestion, Streamlit UI, evaluation, and MCP usage end-to-end.

---

## Prompt 10 — MCP Server (`src/psagent/mcp_server.py` & `README.md`)

### How It Works From the Foundation

1. **What MCP Is and Why `FastMCP` Fits Here**:
   - The **Model Context Protocol (MCP)** lets external AI clients (like Claude Desktop or the MCP Inspector) discover and call our local tools over a standardized **stdio** JSON-RPC channel.
   - Instead of re-implementing retrieval or SQL safety logic, `mcp_server.py` wraps our existing `tools.search_docs`, `tools.describe_database`, and `tools.run_sql` functions with `@mcp.tool(...)`, inheriting every guardrail (read-only URI mode, single-`SELECT` validation, `LIMIT 100`, timeout, and `[source: filename]` citations).

2. **Stdio Safety and Path Anchoring**:
   - Over `stdio` transport, `stdout` is strictly reserved for JSON-RPC frames—so none of the wrapped tool functions print debug text to `stdout`.
   - External MCP clients often launch `python -m psagent.mcp_server` from outside the repo folder (for example, `C:\Windows\System32`). `_resolve_repo_path()` anchors relative `data/ps.db` and `chroma_db/` paths to `_REPO_ROOT` while leaving absolute paths (such as `tmp_path` in tests) untouched.

3. **Client Registration & Testing (`README.md`)**:
   - Added a `claude_desktop_config.json` snippet pointing to `.venv\Scripts\python.exe -m psagent.mcp_server` with `PYTHONPATH` set to `src`.
   - Added the `npx @modelcontextprotocol/inspector` command to interactively inspect and call all three tools before wiring into a desktop client.

### How Everything Connects End-to-End

Every layer of `ps-knowledge-agent` now shares the exact same core modules:
- **Data & Ingestion**: `scripts/make_mock_data.py` → `data/docs/*.md` + `data/ps.db` → `ingest.py` (`chroma_db/`).
- **Capabilities**: `retriever.py` + `sql_tool.py` → `tools.py`.
- **Consumers**:
  1. Built-in explicit agent loop (`agent.py` + `llm.py`) → CLI, `app/streamlit_app.py`, and `eval/run_eval.py`.
  2. External MCP clients (`mcp_server.py`) → Claude Desktop / MCP Inspector.

---

## Prompt 11 — Offline Test Suite, GitHub Actions CI, and Docker Packaging

### How It Works From the Foundation

1. **100% Offline Test Guardrails (`tests/conftest.py` + `tests/*.py`)**:
   - `tests/conftest.py` defines an `autouse=True` fixture that pins `LLM_PROVIDER=fake`, `EMBEDDER=fake`, and clears `GEMINI_API_KEY` before every test so tests never touch external APIs or download HuggingFace weights.
   - Added coverage across all core modules:
     - `ingest` & `retriever`: overlapping chunking, `build_embedder`, `FakeEmbedder` determinism, idempotent upserts + stale cleanup, and full 14-doc corpus retrieval.
     - `sql_tool`: schema inspection, valid `SELECT`/`JOIN` queries, `LIMIT 100` truncation, 21 malicious query patterns, timeouts, and `SqlResult.format_for_llm()`.
     - `agent` & `llm`: docs-only, SQL-only, two-tool (SQL + docs), SQL error self-correction, `MAX_STEPS=6` stop, input validation, and Gemini response parsing.

2. **Continuous Integration (`.github/workflows/ci.yml`)**:
   - Triggers on every `push` and `pull_request` using `ubuntu-latest` and Python `3.11` (with `pip` caching).
   - Runs `ruff check .` to catch style/import/line-length bugs and `pytest -v` with `EMBEDDER=fake` and `LLM_PROVIDER=fake`.

3. **Container Packaging (`Dockerfile` + `.dockerignore`)**:
   - `.dockerignore` excludes `.env` (secrets), `.venv/`, `.git/`, caches, and local databases so secrets never enter the image and builds stay small.
   - `Dockerfile` installs `requirements.txt`, generates NorthStar Rev mock docs and `data/ps.db` via `scripts/make_mock_data.py`, runs `python -m psagent.ingest` to bake `chroma_db/` into the image, exposes port `8501`, and launches `streamlit run app/streamlit_app.py`.

---

## Prompt 12 — Fixing CI `ruff` Import Sorting (`I001`)

### What Happened
- GitHub Actions (`lint-and-test`) failed on `ruff check .` with `I001` (*Organize imports*) because `pyproject.toml` listed `src = ["src", "tests", "app", "scripts", "eval"]` instead of marking the repo root `"."` and `known-first-party = ["psagent", "app", "scripts", "eval"]`.
- Without that setting, Ruff recognized `psagent` (inside `src/`) as first-party, but treated `scripts` and `eval` as third-party packages alongside `pytest`.
- We updated `[tool.ruff]` (`src = ["src", "."]`) and added `[tool.ruff.lint.isort]` (`known-first-party = ["psagent", "app", "scripts", "eval"]`) in `pyproject.toml`, fixed a stray blank line in `tests/test_agent.py` imports, and pushed to trigger a clean CI run.

---

## Prompt 13 — Pinning `mcp==1.23.1` for `FastMCP` Compatibility

### What Happened
- After `ruff check .` passed in CI, `pytest -v` failed during test collection on `from mcp.server.fastmcp import FastMCP` because `requirements.txt` pinned `mcp==2.3.0`, and MCP SDK `2.x` renamed `FastMCP` to `MCPServer` (`mcp.server.mcpserver`).
- We pinned `mcp==1.23.1` in `requirements.txt` (matching the v1 `FastMCP` API requested and already installed locally) and pushed the fix so CI runs the full `pytest` suite cleanly.

---

## Prompt 14 — Fixing `test_agent_two_tool_question` (`result_preview` vs `raw_output`)

### What Happened
- 47 of 48 pytest tests passed in GitHub Actions, and `test_agent_two_tool_question` failed on `assert "03_erp_error_codes_and_fixes.md" in result.trace[2].result_preview`.
- Why? `FakeEmbedder` returned `11_gross_to_net_reconciliation_playbook.md` at rank 1 (`0.2486`) and `03_erp_error_codes_and_fixes.md` at rank 2 (`0.2465`) for `"ERP-2012 NDC-11 remediation"`. Because `result_preview` truncates at 160 characters, it only displayed chunk #1, while chunk #2 (`03_erp_error_codes_and_fixes.md`) was present in `result.trace[2].raw_output`.
- Updated the assertion in `tests/test_agent.py` to check `result.trace[2].raw_output` (which holds all `k=3` retrieved chunks), verified all other `FakeEmbedder` test queries, and pushed to `origin/main`.

---

## Prompt 15 — Professional `README.md` & Documentation Polish

### What Was Done
- Wrote a complete, honest `README.md` covering:
  - One-paragraph project overview and a Mermaid architecture flowchart (`User -> Agent Loop -> LLMProvider / Tools -> ChromaDB / SQLite -> Answer`).
  - UI screenshot placeholder (`docs/ui-screenshot.png`), feature list, and tech stack rationale table.
  - Full Quickstart (`venv`, `.env`, mock data, ingestion, Streamlit UI, CLI, tests, and eval), plus MCP Server (Claude Desktop + Inspector) and Docker sections.
  - A **90-second 4-question demo script** and illustrative sample traces grounded in the mock dataset.
  - Honest evaluation section noting that `eval/results.md` has not yet been generated by a live Gemini run, alongside safety design, limitations, and future work.
