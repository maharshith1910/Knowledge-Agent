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

Copy `.env.example` to `.env` and fill in any API key needed for live LLM runs.

## Lint and Test

```powershell
ruff check .
pytest
```
