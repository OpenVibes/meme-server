"""Settings, all from MEMESERVER_* environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Settings:
    data: Path = Path("/data")
    store: Path = Path("/store")
    host: str = "0.0.0.0"
    port: int = 8740
    registration: str = "closed"
    public_url: str = ""
    tz: str = "UTC"
    models_url: str = "http://127.0.0.1:8745"
    ollama_url: str = "http://127.0.0.1:11434"
    vision_model: str = "qwen3.5:9b"
    max_upload_mb: int = 100
    trash_days: int = 30
    demo: bool = False
    # Stand-ins for the models service and Ollama (demo and tests); None = talk to the real ones.
    fake_models: Any = field(default=None, repr=False)
    fake_ollama: Any = field(default=None, repr=False)

    @property
    def max_upload(self) -> int:
        return self.max_upload_mb << 20

    @classmethod
    def from_env(cls) -> Settings:
        def get(name: str, default: str) -> str:
            return os.environ.get("MEMESERVER_" + name, default).strip()

        return cls(
            data=Path(get("DATA", "/data")),
            store=Path(get("STORE", "/store")),
            host=get("HOST", "0.0.0.0"),
            port=int(get("PORT", "8740")),
            registration=get("REGISTRATION", "closed").lower(),
            public_url=get("PUBLIC_URL", "").rstrip("/"),
            tz=get("TZ", "UTC") or "UTC",
            models_url=get("MODELS_URL", cls.models_url).rstrip("/"),
            ollama_url=get("OLLAMA_URL", cls.ollama_url).rstrip("/"),
            vision_model=get("VISION_MODEL", cls.vision_model),
            max_upload_mb=int(get("MAX_UPLOAD_MB", "100")),
        )
