"""Configuración de Bond: carga de `.env` y selección de modo dry/live (SPEC 5.1).

Fuentes: variables de entorno del proceso, y después `.env` en el directorio de
trabajo (sin sobrescribir lo que ya esté en el entorno). Nunca se imprimen
valores de claves: los campos secretos no aparecen en `repr`.

Tabla de variables:

| Variable              | Default                   | Efecto                                                        |
|-----------------------|---------------------------|---------------------------------------------------------------|
| ANTHROPIC_API_KEY     | (vacía)                   | Si está presente, `llm_mode == "live"`; si no, `"dry"`.       |
| BOND_LLM_MODEL        | claude-sonnet-5-5         | Modelo de Claude que usan los agentes.                        |
| OLLAMA_URL            | http://localhost:11434    | Servidor Ollama (solo refuerza el tachado de nombres).        |
| OLLAMA_MODEL          | qwen3.5:9b                | Modelo local de Ollama.                                       |
| BOND_DB_URL           | sqlite:///bond.db         | URL de la base de datos local (SQLAlchemy).                   |
| EMAIL_PROVIDER        | dry                       | `dry` (escribe en outbox/), `smtp` o `resend`. Otro valor ⇒ ValueError. |
| SMTP_HOST             | (vacía)                   | Servidor SMTP (solo si EMAIL_PROVIDER=smtp).                  |
| SMTP_PORT             | 587                       | Puerto SMTP (entero).                                         |
| SMTP_USER             | (vacía)                   | Usuario SMTP.                                                 |
| SMTP_PASSWORD         | (vacía)                   | Contraseña SMTP. Secreta.                                     |
| SMTP_FROM             | (vacía)                   | Remitente de los correos.                                     |
| RESEND_API_KEY        | (vacía)                   | Clave de Resend (solo si EMAIL_PROVIDER=resend). Secreta.     |
| EMAIL_ALLOWLIST       | (vacía)                   | Dominios destinatarios permitidos, separados por comas. Vacía = nada permitido. |
| BOND_HOST_URL         | (vacía)                   | URL de bond-host (publicación de mini-apps).                  |
| BOND_HOST_TOKEN       | (vacía)                   | Token de servicio para bond-host. Secreto.                    |

Regla de modo: falta de `ANTHROPIC_API_KEY` ⇒ modo `dry`, que devuelve respuestas
deterministas marcadas `"stub": true` y nunca lanza excepción por falta de clave.

Uso:
    from bond.core.config import get_settings
    settings = get_settings()
    if settings.llm_mode == "live": ...

En tests, llamar `reset_settings()` después de cambiar el entorno.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(".env")
EMAIL_PROVIDERS = ("dry", "smtp", "resend")


def _read(env: Mapping[str, str], name: str, default: str) -> str:
    """Valor de la variable o `default` si no existe o está vacía (espacios incluidos)."""
    value = env.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def _parse_list(raw: str) -> list[str]:
    """'a.com, b.com' -> ['a.com', 'b.com']. Vacío -> []."""
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str = field(default="", repr=False)
    bond_llm_model: str = "claude-sonnet-5-5"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:9b"
    bond_db_url: str = "sqlite:///bond.db"
    email_provider: str = "dry"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)
    smtp_from: str = ""
    resend_api_key: str = field(default="", repr=False)
    email_allowlist: list[str] = field(default_factory=list)
    bond_host_url: str = ""
    bond_host_token: str = field(default="", repr=False)

    @property
    def llm_mode(self) -> str:
        """'live' si hay ANTHROPIC_API_KEY; si no, 'dry'."""
        return "live" if self.anthropic_api_key else "dry"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Construye Settings desde un mapeo (por defecto `os.environ`). No lee `.env`."""
        source = os.environ if env is None else env
        provider = _read(source, "EMAIL_PROVIDER", "dry").lower()
        if provider not in EMAIL_PROVIDERS:
            raise ValueError(f"EMAIL_PROVIDER debe ser uno de {', '.join(EMAIL_PROVIDERS)}")
        try:
            smtp_port = int(_read(source, "SMTP_PORT", "587"))
        except ValueError as exc:
            raise ValueError("SMTP_PORT debe ser un entero") from exc
        return cls(
            anthropic_api_key=_read(source, "ANTHROPIC_API_KEY", ""),
            bond_llm_model=_read(source, "BOND_LLM_MODEL", "claude-sonnet-5-5"),
            ollama_url=_read(source, "OLLAMA_URL", "http://localhost:11434"),
            ollama_model=_read(source, "OLLAMA_MODEL", "qwen3.5:9b"),
            bond_db_url=_read(source, "BOND_DB_URL", "sqlite:///bond.db"),
            email_provider=provider,
            smtp_host=_read(source, "SMTP_HOST", ""),
            smtp_port=smtp_port,
            smtp_user=_read(source, "SMTP_USER", ""),
            smtp_password=_read(source, "SMTP_PASSWORD", ""),
            smtp_from=_read(source, "SMTP_FROM", ""),
            resend_api_key=_read(source, "RESEND_API_KEY", ""),
            email_allowlist=_parse_list(_read(source, "EMAIL_ALLOWLIST", "")),
            bond_host_url=_read(source, "BOND_HOST_URL", ""),
            bond_host_token=_read(source, "BOND_HOST_TOKEN", ""),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Settings del proceso. Carga `.env` sin sobrescribir el entorno; cacheado."""
    load_dotenv(ENV_FILE, override=False)
    return Settings.from_env(os.environ)


def reset_settings() -> None:
    """Olvida la caché de `get_settings()` (para tests o tras cambiar el entorno)."""
    get_settings.cache_clear()
