# Copilot Mirror

Local AI coding assistant with a Python/FastAPI/LangGraph backend (backend/) and an IntelliJ/PyCharm plugin (intellij/).

## Run Backend
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirement.txt
COPILOT_MIRROR_WORKSPACE=$(pwd) PYTHONPATH=src uvicorn copilot_mirror.api:app --host 127.0.0.1 --port 8000
```

## Run IntelliJ / PyCharm Plugin
```bash
cd intellij
./gradlew clean buildPlugin runIde
```
