import os
from pathlib import Path

HOST = os.environ.get("MEMESERVER_MODELS_HOST", "127.0.0.1")
PORT = int(os.environ.get("MEMESERVER_MODELS_PORT", "8745"))
WEIGHTS = Path(os.environ.get("MEMESERVER_MODELS_DIR", "/models"))
TOKEN_FILE = Path(os.environ.get("MEMESERVER_MODELS_TOKEN_FILE", "/data/models.token"))
IDLE_SECONDS = int(os.environ.get("MEMESERVER_MODELS_IDLE", "90"))
MAX_BODY = 60 * 1024 * 1024
MAX_PIXELS = 40_000_000
