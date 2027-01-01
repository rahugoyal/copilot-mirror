from enum import Enum

SENSITIVE_FILENAMES = {
    "credentials.json",
}

SENSITIVE_SUFFIXES = {
    ".pem",
    ".key",
}

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".idea",
    ".gradle",
}

BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".zip",
    ".apk",
    ".aab",
    ".class",
    ".so",
    ".db",
    ".sqlite",
}

MAX_FILE_SIZE_BYTES = 1_000_000


class OperationType(str, Enum):
    READ = "read"
    WRITE = "write"
