# ps-knowledge-agent

Agentic RAG system for the fictional **NorthStar Rev** Professional Services team.
Answers questions with citations using two mock knowledge sources:
1. Markdown playbooks and docs indexed in ChromaDB.
2. A SQLite database queried via read-only SQL.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in `GEMINI_API_KEY` for live LLM runs.

## Quickstart

```powershell
# Generate fictional NorthStar Rev docs and SQLite database
python scripts/make_mock_data.py

# Index markdown docs into chroma_db/
$env:PYTHONPATH="src"; python -m psagent.ingest

# Ask the agent from the CLI
$env:PYTHONPATH="src"; python -m psagent.agent "How do we fix NSR-API-429?"

# Launch the Streamlit chat UI
streamlit run app/streamlit_app.py

# Run the offline/live evaluation suite
python eval/run_eval.py --limit 5
```

## MCP Server (Claude Desktop & MCP Inspector)

`src/psagent/mcp_server.py` exposes `search_docs`, `describe_database`, and `run_sql` over **stdio** using `FastMCP` with the same read-only SQL and retrieval guardrails.

### Register in Claude Desktop

Add this entry to your Claude Desktop config (`%APPDATA%\Claude\claude_desktop_config.json` on Windows, or `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS), adjusting the repo path for your machine:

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

*(On macOS/Linux, point `"command"` to `/path/to/Knowledge-Agent/.venv/bin/python` and `"PYTHONPATH"` to `/path/to/Knowledge-Agent/src`.)*

### Test with the MCP Inspector

Run the official MCP Inspector (requires Node.js `npx`) from the repo root:

```powershell
$env:PYTHONPATH="src"
npx @modelcontextprotocol/inspector .\.venv\Scripts\python.exe -m psagent.mcp_server
```

In the Inspector UI, connect via **STDIO**, list tools, and test calling `describe_database`, `run_sql`, and `search_docs`.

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

## Lint and Test

```powershell
ruff check .
pytest
```
