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
│   │   ├── api.py              # FastAPI bridge (/chat, /chat/approve)
│   │   ├── agent_graph.py      # LangGraph Ask / Change mode agent loop
│   │   ├── graph.py            # Intent-routing graph
│   │   ├── intent.py           # Request intent classifier
│   │   ├── model.py            # LLM client factory
│   │   ├── errors.py           # Custom exceptions
│   │   ├── mcp_tools.py        # MCP schema -> LangChain tool adapter
│   │   ├── mcp_server_stdio.py # Stdio MCP workspace server
│   │   ├── tools/              # Tool registry & workspace tools
│   │   └── workspace/          # Safe workspace file operations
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
COPILOT_MIRROR_WORKSPACE=$(pwd) PYTHONPATH=src uvicorn copilot_mirror.api:app --host 127.0.0.1 --port 8000
```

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
