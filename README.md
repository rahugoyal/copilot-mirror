# Copilot Mirror

Local AI coding assistant with a Python/FastAPI/LangGraph backend (`backend/`) and an IntelliJ/PyCharm plugin (`intellij/`).

## Project Structure
```text
.
├── .github/workflows/ci.yml    # GitHub Actions CI (backend tests + plugin build)
├── backend/
│   ├── .env.example            # Template for GROQ_API_KEY & COPILOT_MIRROR_WORKSPACE
│   ├── pyproject.toml          # pytest configuration
│   ├── requirement.txt         # Python dependencies
│   ├── src/copilot_mirror/
│   │   ├── api/
│   │   │   ├── app.py          # FastAPI app factory
│   │   │   ├── routes/chat.py  # /chat and /chat/approve router
│   │   │   ├── schemas.py      # Pydantic request models
│   │   │   └── service.py      # Chat & approval orchestration
│   │   ├── agents/
│   │   │   ├── agent_graph.py  # LangGraph Ask / Change mode agent loop
│   │   │   ├── graph.py        # Intent-routing graph
│   │   │   └── intent.py       # Request intent classifier
│   │   ├── core/
│   │   │   ├── errors.py       # Custom exceptions
│   │   │   └── model.py        # LLM client factory
│   │   ├── mcp/
│   │   │   ├── server_stdio.py # Stdio MCP workspace server
│   │   │   └── tools.py        # MCP schema -> LangChain tool adapter
│   │   ├── tools/
│   │   │   ├── registry.py     # Tool registry & approval policies
│   │   │   └── workspace_tools.py
│   │   └── workspace/
│   │       ├── constants.py    # Limits, ignore lists, sensitive patterns
│   │       ├── security.py     # Path & binary safety checks
│   │       ├── search.py       # Text search, AST symbol search, overview
│   │       └── model.py        # Workspace read/write/replace/delete API
│   └── tests/                  # Unit & LLM-marked tests
└── intellij/                   # IntelliJ / PyCharm Gradle plugin
    └── src/main/kotlin/com/copilot_mirror/plugin/
```

## Setup & Run Backend
```bash
cd backend
cp .env.example .env            # Fill in GROQ_API_KEY
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirement.txt
COPILOT_MIRROR_WORKSPACE=$(pwd) PYTHONPATH=src uvicorn copilot_mirror.api.app:app --host 127.0.0.1 --port 8000
```

> If you use the stdio MCP server in `~/.copilot-mirror/mcp_servers.json`, update its module argument to `-m copilot_mirror.mcp.server_stdio`.

## Run Tests
```bash
cd backend
pytest -m "not llm"
```

## Run IntelliJ / PyCharm Plugin
```bash
cd intellij
./gradlew clean buildPlugin runIde
```
