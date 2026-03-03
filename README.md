# CogniVault

Enterprise AI orchestration platform. Multi-provider fan-out, evidence-driven refinement, citation-based accuracy.

## Quick Start

```bash
cd fastapi-app
cp .env.example .env
# Add your API keys to .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 in your browser.

## Features

- Multi-provider AI orchestration (OpenAI, Anthropic, xAI)
- Evidence chunking + citation-based refinement
- SQLite persistence (Postgres-ready)
- Project/thread management (ChatGPT-like UX)
- Memory scoping (project-only vs user-global)
- Full-text search via FTS5
- SSE streaming with structured content blocks
- File upload with PDF/text extraction

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |
| POST | `/api/chat` | Main chat endpoint (SSE) |
| GET | `/api/projects` | List projects |
| POST | `/api/projects` | Create project |
| GET | `/api/projects/{id}/threads` | List threads |
| POST | `/api/projects/{id}/threads` | Create thread |
| GET | `/api/threads/{id}` | Get thread + messages |
| PATCH | `/api/threads/{id}` | Update title/memory mode |
| POST | `/api/upload` | File upload with chunking |
| GET | `/api/search?q=...` | Full-text search |

## Production

```bash
chmod +x run.sh
WORKERS=4 ./run.sh
```
