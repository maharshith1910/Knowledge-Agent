# ps-knowledge-agent

An explicit-loop agentic RAG system built for the fictional **NorthStar Rev** Professional Services team (a fictional life-sciences revenue-software company). Given a natural-language question, the agent decides whether to search markdown playbooks in a local ChromaDB vector store, inspect and query a read-only SQLite operational database, or combine both in multiple steps—returning grounded answers with `[source: filename]` citations, the SQL executed, and an inspectable step-by-step tool trace.

---

## Architecture

```mermaid
flowchart LR
    User["User (CLI / Streamlit UI / MCP Client)"] --> Agent["Explicit Agent Loop (MAX_STEPS = 6)"]
    Agent -->|"Prompt + messages + tool schemas"| LLM["LLMProvider (GeminiLLM / FakeLLM)"]
    LLM -->|"Tool calls"| Tools["Tool Dispatcher (tools.py)"]
    Tools -->|"search_docs(query, k)"| VectorDB["ChromaDB (chroma_db/)"]
    Tools -->|"describe_database() / run_sql(sql)"| SQLite["SQLite Read-Only (?mode=ro)"]
    VectorDB -->|"Ranked chunks + [source: filename]"| Tools
    SQLite -->|"Schema or <= 100 rows / readable error"| Tools
    Tools -->|"Append tool outputs"| Agent
    LLM -->|"Final cited answer"| User
```

## UI Screenshot

> **Screenshot placeholder**: After starting the Streamlit app (`streamlit run app/streamlit_app.py`), capture a screenshot showing an answer with its expanded **Agent trace** panel and save it at `docs/ui-screenshot.png` (then replace the notice below).
>
> `![NorthStar Rev PS Assistant UI](docs/ui-screenshot.png)`

---

## Features

- **Explicit agent loop (`src/psagent/agent.py`)**: Manual Python loop capped at `MAX_STEPS = 6` (with SDK automatic function calling disabled) returning both `final_answer` and a structured `trace` of every tool call.
- **Dual knowledge retrieval**:
  - Unstructured markdown playbooks (`data/docs/*.md`) chunked with overlap and indexed in ChromaDB (`src/psagent/ingest.py`, `src/psagent/retriever.py`).
  - Structured customer, implementation, ticket, and BI report tables (`data/ps.db`) queried via strict read-only SQL (`src/psagent/sql_tool.py`).
- **Swappable model & embedding backends**: `LLMProvider` (`GeminiLLM` via `google-genai`, or `FakeLLM` for offline tests) and `Embedder` (`all-MiniLM-L6-v2` via `sentence-transformers`, or deterministic SHA-256 `FakeEmbedder`).
- **Streamlit chat UI (`app/streamlit_app.py`)**: Chat history, expandable **Agent trace** per answer, sidebar example questions, **Re-run ingestion** button, fictional-data notice, and friendly error handling.
- **MCP server (`src/psagent/mcp_server.py`)**: Exposes `search_docs`, `describe_database`, and `run_sql` over `stdio` using `FastMCP`.
- **Offline evaluation & CI**: 15-question benchmark (`eval/questions.json`, `eval/run_eval.py`) and GitHub Actions running `ruff` + `pytest` offline with `EMBEDDER=fake` and `FakeLLM`.

---

## Tech Stack & Why Each Was Chosen

| Component | Choice | Why |
| --- | --- | --- |
| Runtime | Python 3.11+ | Modern typing (`X \| None`), clean `dataclasses`, and strong AI/MCP SDK support. |
| LLM SDK | `google-genai` (behind `LLMProvider`) | Official Gemini SDK with manual function calling support (`AutomaticFunctionCallingConfig(disable=True)`), isolated behind one interface so providers can be swapped. |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) | Fast local embeddings with no paid embedding API required; paired with `FakeEmbedder` for zero-download offline tests. |
| Vector Store | `chromadb` (persistent local) | Simple disk-persisted cosine index (`chroma_db/`) requiring no external server for local demos or Docker builds. |
| Structured DB | `sqlite3` (Python stdlib) | Zero-setup relational DB with OS-level `?mode=ro` URI mode, `set_authorizer`, and `set_progress_handler`. |
| UI | `streamlit` | Rapid interactive chat interface with `st.expander` to expose tool traces cleanly. |
| MCP Server | `mcp` (`FastMCP` v1) | Standard `stdio` JSON-RPC server so Claude Desktop and MCP Inspector reuse the exact same guarded tools. |
| Config & Quality | `python-dotenv`, `pytest`, `ruff` | `.env`-only configuration (`.env` gitignored), offline tests, and fast linting/import sorting. |

---

## Quickstart

### 1. Create a virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure `.env`

Copy `.env.example` to `.env` and add your Gemini API key (leave `EMBEDDER=local` for real embeddings or set `EMBEDDER=fake` for lightweight testing):

```powershell
Copy-Item .env.example .env
```

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-2.5-flash
EMBEDDER=local
```

### 3. Generate mock data and ingest docs

```powershell
python scripts/make_mock_data.py
$env:PYTHONPATH="src"; python -m psagent.ingest
```

### 4. Run the Streamlit UI (or CLI agent)

```powershell
streamlit run app/streamlit_app.py
```

Or ask a single question from the terminal:

```powershell
$env:PYTHONPATH="src"; python -m psagent.agent "How do we fix NSR-API-429?"
```

### 5. Run lint and offline tests

```powershell
ruff check .
pytest -v
```

### 6. Run the evaluation suite

```powershell
python eval/run_eval.py
# Or evaluate a subset quickly:
python eval/run_eval.py --limit 5
```

---

## 90-Second Demo Script

Ask these **4 questions in order** in the Streamlit UI to demonstrate doc retrieval, SQL querying, multi-tool reasoning, and honest refusal:

1. **Doc-only (error runbook + citation)**:
   > `"How do we fix error code NSR-FILE-204 in SFTP file exchange?"`
   - *What to point out*: Open **Agent trace** to show a single `search_docs` call and `[source: 01_erp_file_based_exchange_runbook.md]` inline citation.
2. **Database-only (schema discovery + aggregation SQL)**:
   > `"How many customers are in each tier (Enterprise, Strategic, Growth)?"`
   - *What to point out*: The agent calls `describe_database` before `run_sql`, returns `Enterprise: 12`, `Growth: 10`, `Strategic: 8`, and displays the `SELECT` query used.
3. **Two-tool (SQL lookup + policy doc lookup)**:
   > `"What tier is Vanguard MedTech in, and how many quarterly advisory configuration hours does that tier include?"`
   - *What to point out*: The agent queries `data/ps.db` (`Vanguard MedTech` -> `Enterprise`), then searches docs (`13_customer_tier_sla_matrix.md` -> `40 hours per quarter`), combining both sources.
4. **Unanswerable (hallucination check / refusal)**:
   > `"What is the Wi-Fi password for the NorthStar Rev Boston office?"`
   - *What to point out*: The agent finds no supporting evidence and refuses cleanly instead of guessing.

---

## Example Questions & Sample Traces

Illustrative traces matching the actual mock dataset (`seed=42`) and agent loop format:

### Example 1 — Docs-only (`How do we fix NSR-API-429?`)

```text
Answer:
For NSR-API-429 (Rate Limit Exceeded above 120 requests/minute), respect the `Retry-After`
header, use exponential backoff with jitter, and batch up to 500 records per request
[source: 02_erp_api_based_exchange_runbook.md].

Trace (1 tool call, stopped=completed):
  [step 1] search_docs({'query': 'NSR-API-429 rate limit Retry-After', 'k': 4}) ->
    [source: 02_erp_api_based_exchange_runbook.md] (chunk 0, similarity=...) ...
```

### Example 2 — Two-tool (`Vanguard MedTech` tier + advisory hours)

```text
Answer:
Vanguard MedTech is in the `Enterprise` tier (EMEA), which includes up to 40 hours per
quarter of advisory configuration, custom LookML explores, and ERP mapping tuning
[source: 13_customer_tier_sla_matrix.md].

SQL used:
SELECT name, region, tier FROM customers WHERE name = 'Vanguard MedTech'

Trace (3 tool calls, stopped=completed):
  [step 1] describe_database({}) -> Table: customers (30 rows) Columns: id ...
  [step 2] run_sql({'sql': "SELECT name, region, tier FROM customers WHERE name = 'Vanguard MedTech'"}) ->
    name | region | tier / Vanguard MedTech | EMEA | Enterprise
  [step 3] search_docs({'query': 'Enterprise tier advisory configuration hours', 'k': 4}) ->
    [source: 13_customer_tier_sla_matrix.md] (chunk 0, similarity=...) ...
```

---

## Evaluation Results

`eval/results.md` is generated by `python eval/run_eval.py` across the 15 ground-truth questions in [eval/questions.json](eval/questions.json) (5 docs, 5 SQL, 3 two-tool, 2 unanswerable).

> **Status note**: `eval/results.md` has not yet been generated by a live Gemini run in this environment (`.venv` installation and a live API run have not been executed locally yet). Once you run `python eval/run_eval.py`, copy the generated summary table from `eval/results.md` here:

| Metric | Value (`eval/results.md`) |
| --- | --- |
| Questions evaluated | Pending (15 in `eval/questions.json`) |
| Tool-routing accuracy | Pending — run `python eval/run_eval.py` |
| Retrieval hit rate | Pending — run `python eval/run_eval.py` |
| Keyword match rate | Pending — run `python eval/run_eval.py` |
| Refusal correctness | Pending — run `python eval/run_eval.py` |
| Average steps | Pending — run `python eval/run_eval.py` |

---

## Safety Design

- **Four-layer read-only SQLite guardrails (`src/psagent/sql_tool.py`)**:
  1. **Lexical scanner & quote masking**: Rejects `--` and `/* ... */` comments, unterminated quotes, multiple statements / embedded `;`, non-`SELECT` queries, and DDL/DML/control keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `ATTACH`, `PRAGMA`, `WITH`, etc.).
  2. **OS read-only URI**: Opens `data/ps.db` via `?mode=ro`.
  3. **SQLite C-level authorizer**: `conn.set_authorizer()` allows only `SQLITE_SELECT`, `SQLITE_READ`, and safe `SQLITE_FUNCTION` calls (blocking `load_extension`).
  4. **Resource caps**: Wraps queries with `LIMIT 101` (capping output at 100 rows and reporting `truncated`) and enforces a `5.0s` timeout via `conn.set_progress_handler()`.
- **Self-correction & refusal**: Invalid SQL returns readable hints (`Call describe_schema()...`) so the agent can fix mistakes; the system prompt instructs the agent to say it does not know when neither source supports an answer.
- **Secret hygiene**: `.env` is excluded in both `.gitignore` and `.dockerignore`.

---

## Limitations

- **Fictional small corpus**: All 14 markdown docs and 330 total SQLite rows (`30` customers, `40` implementations, `200` tickets, `60` reports) are synthetic mock data generated by `scripts/make_mock_data.py`.
- **No authentication or access control**: Anyone with access to the Streamlit UI or MCP server can query all mock tables and docs.
- **Single-node local storage**: ChromaDB and SQLite run on local disk (`chroma_db/`, `data/ps.db`), not suited for multi-writer concurrent production traffic.
- **Basic chunking & offline embedder**: `ingest.py` uses whitespace token windows (`500` tokens, `50` overlap) rather than markdown-heading-aware splitting, and `FakeEmbedder` is keyword-hash-based (meant only for deterministic offline CI, not semantic recall).
- **Single-turn agent context**: `run_agent(question)` evaluates each question independently without multi-turn conversational memory across prior chat turns.

---

## Future Work

- **Real enterprise connectors**: Sync live runbooks from Confluence/Notion and operational data from ERP, Jira/Zendesk, and Looker APIs.
- **Authentication & per-user RBAC**: Enforce SSO login and tenant/role-scoped SQL & vector filtering (`ps_readonly` vs `ps_configurator`).
- **Managed vector & relational stores**: Move from local ChromaDB + SQLite to a managed vector database (e.g., pgvector/Qdrant) and read-replica Postgres.
- **Observability & scheduled evals**: Emit OpenTelemetry traces (token cost, step latency, SQL error rate) and run live LLM eval regressions in CI.

---

## MCP Server (Claude Desktop & MCP Inspector)

`src/psagent/mcp_server.py` exposes `search_docs`, `describe_database`, and `run_sql` over **stdio** using `FastMCP` with the same read-only SQL and retrieval guardrails.

### Register in Claude Desktop

Add this entry to `%APPDATA%\Claude\claude_desktop_config.json` (Windows) or `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS), adjusting paths for your machine:

```json
{
  "mcpServers": {
    "ps-knowledge-agent": {
      "command": "C:\\Users\\Admin\\Desktop\\Knowledge-Agent\\.venv\\Scripts\\python.exe",
      "args": ["-m", "psagent.mcp_server"],
      "env": {
        "PYTHONPATH": "C:\\Users\\Admin\\Desktop\\Knowledge-Agent\\src"
      }
    }
  }
}
```

### Test with the MCP Inspector

```powershell
$env:PYTHONPATH="src"
npx @modelcontextprotocol/inspector .\.venv\Scripts\python.exe -m psagent.mcp_server
```

---

## Docker

Build the image (installs dependencies, generates NorthStar Rev mock data, and runs ChromaDB ingestion):

```powershell
docker build -t ps-knowledge-agent .
```

*(Optional fast offline build without downloading `all-MiniLM-L6-v2`: `docker build --build-arg EMBEDDER=fake -t ps-knowledge-agent .`)*

Run the Streamlit app on port `8501` using your `.env` configuration:

```powershell
docker run --rm -p 8501:8501 --env-file .env ps-knowledge-agent
```

Then open [http://localhost:8501](http://localhost:8501) in your browser.
