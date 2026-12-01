"""Offline configuration validation; this module never makes network calls."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    rag_base_url: str = field(repr=False)
    rag_api_key: str = field(repr=False)
    lehmus_base_url: str = field(repr=False)
    lehmus_api_key: str = field(repr=False)
    judge_model: str
    secondary_model: str
    embedding_model: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        values = os.environ if env is None else env
        names = (
            "RAG_BASE_URL",
            "RAG_API_KEY",
            "LEHMUS_BASE_URL",
            "LEHMUS_API_KEY",
            "LEHMUS_JUDGE_MODEL",
            "LEHMUS_SECONDARY_MODEL",
            "LEHMUS_EMBEDDING_MODEL",
        )
        missing = [name for name in names if not values.get(name, "").strip()]
        if missing:
            raise ValueError("Missing environment variables: " + ", ".join(missing))
        for name in ("RAG_BASE_URL", "LEHMUS_BASE_URL"):
            try:
                url = urlsplit(values[name].strip())
                valid = (
                    url.scheme == "https"
                    and bool(url.hostname)
                    and not (url.username or url.password or url.query or url.fragment)
                )
            except ValueError:
                valid = False
            if not valid:
                raise ValueError(f"Invalid HTTPS base URL in {name}")
        return cls(*(values[name].strip() for name in names))
