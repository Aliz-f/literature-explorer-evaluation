"""Offline configuration validation; this module never makes network calls."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from dotenv import dotenv_values


def _validate_https_url(value: str, name: str) -> str:
    value = value.strip().rstrip("/")
    try:
        url = urlsplit(value)
        valid = (
            url.scheme == "https"
            and bool(url.hostname)
            and not (url.username or url.password or url.query or url.fragment)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f"Invalid HTTPS base URL in {name}")
    return value


@dataclass(frozen=True)
class LehmusSettings:
    """Credentials and model routing for Lehmus-only work.

    Representation deliberately omits the private URL and API key. LiteratureExplorer
    credentials are neither loaded nor required by Phase 1.6.
    """

    base_url: str = field(repr=False)
    api_key: str = field(repr=False)
    primary_model: str
    secondary_model: str

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        dotenv_path: str | os.PathLike[str] | None = ".env",
    ) -> LehmusSettings:
        values: dict[str, str] = {}
        if env is None:
            if dotenv_path is not None:
                values.update(
                    {
                        key: value
                        for key, value in dotenv_values(dotenv_path).items()
                        if value is not None
                    }
                )
            values.update(os.environ)
        else:
            values.update(env)
        required = (
            "LEHMUS_BASE_URL",
            "LEHMUS_API_KEY",
            "LEHMUS_SECONDARY_MODEL",
            "LEHMUS_JUDGE_MODEL",
        )
        missing = [name for name in required if not values.get(name, "").strip()]
        if missing:
            raise ValueError("Missing environment variables: " + ", ".join(missing))
        return cls(
            base_url=_validate_https_url(values["LEHMUS_BASE_URL"], "LEHMUS_BASE_URL"),
            api_key=values["LEHMUS_API_KEY"].strip(),
            primary_model=values["LEHMUS_SECONDARY_MODEL"].strip(),
            secondary_model=values["LEHMUS_JUDGE_MODEL"].strip(),
        )


@dataclass(frozen=True)
class RAGSettings:
    """Credentials for LiteratureExplorer-only work.

    The private URL and API key are deliberately omitted from representations. Loading this
    class never requires any Lehmus settings.
    """

    base_url: str = field(repr=False)
    api_key: str = field(repr=False)
    service_identity: str = "literatureexplorer"

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        dotenv_path: str | os.PathLike[str] | None = ".env",
    ) -> RAGSettings:
        values: dict[str, str] = {}
        if env is None:
            if dotenv_path is not None:
                values.update(
                    {
                        key: value
                        for key, value in dotenv_values(dotenv_path).items()
                        if value is not None
                    }
                )
            values.update(os.environ)
        else:
            values.update(env)
        required = ("RAG_BASE_URL", "RAG_API_KEY")
        missing = [name for name in required if not values.get(name, "").strip()]
        if missing:
            raise ValueError("Missing environment variables: " + ", ".join(missing))
        service_identity = values.get("RAG_SERVICE_ID", "literatureexplorer").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", service_identity):
            raise ValueError("Invalid non-secret service identity in RAG_SERVICE_ID")
        return cls(
            base_url=_validate_https_url(values["RAG_BASE_URL"], "RAG_BASE_URL"),
            api_key=values["RAG_API_KEY"].strip(),
            service_identity=service_identity,
        )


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
            _validate_https_url(values[name], name)
        return cls(*(values[name].strip() for name in names))
