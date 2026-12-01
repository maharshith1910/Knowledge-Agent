# Project: ps-knowledge-agent
Goal: a Python agentic RAG system that answers questions for a FICTIONAL Professional Services team at a fictional life-sciences revenue-software company called "NorthStar Rev".
Two knowledge sources: (1) markdown docs searched via a vector DB, (2) a SQLite database queried with read-only SQL.
An LLM agent decides which tool(s) to call, can call several in a row, and answers with citations.

Rules:
- Python 3.11+, type hints, small functions, docstrings that explain WHY.
- Beginner-readable code with comments on non-obvious steps.
- Config only via .env (python-dotenv). Commit .env.example, never .env.
- Tests must run offline with NO API key: use a FakeLLM and a FakeEmbedder.
- Never use real company data. Everything is mock data.
- Minimal dependencies, pinned in requirements.txt.
- After every task: run pytest and ruff, then show me the exact commands and their output.
- Keep the LLM provider behind one small interface so providers can be swapped.

Layout:
src/psagent/{config.py, llm.py, ingest.py, retriever.py, sql_tool.py, tools.py, agent.py, mcp_server.py}
app/streamlit_app.py
scripts/make_mock_data.py
data/docs/*.md
eval/{questions.json, run_eval.py}
tests/
.github/workflows/ci.yml
Dockerfile, README.md, requirements.txt, .env.example
