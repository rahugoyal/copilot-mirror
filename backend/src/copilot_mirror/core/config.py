import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_ROOT = BACKEND_DIR.parent
BACKEND_ENV_FILE = BACKEND_DIR / ".env"


def load_backend_env() -> None:
    if BACKEND_ENV_FILE.exists():
        load_dotenv(dotenv_path=BACKEND_ENV_FILE, override=True)
    else:
        load_dotenv(override=True)


def get_default_workspace_root() -> Path:
    configured = os.getenv("COPILOT_MIRROR_WORKSPACE")
    if configured:
        return Path(configured).expanduser().resolve()
    return REPO_ROOT.resolve()
