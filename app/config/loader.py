"""
Configuration loader.

Precedence (highest wins): environment variables > .env file > config.yaml.

Design note: application code never reads os.environ or parses YAML directly.
Everything goes through Config.get(). This is deliberate: when a future
Secret Manager (Document 08 territory) replaces .env as the source of
secret values, only this module changes — no call site elsewhere in the
codebase needs to know where a value came from.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


def _parse_dotenv(path: Path) -> dict[str, str]:
    """Minimal .env parser (KEY=VALUE per line, '#' comments, blank lines
    ignored). Deliberately hand-rolled rather than depending on
    python-dotenv — see DEPENDENCIES.md for the reasoning."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def _flatten(prefix: str, data: Any, out: dict[str, Any]) -> None:
    """Flatten nested YAML into dotted keys, e.g. database.path."""
    if isinstance(data, dict):
        for k, v in data.items():
            _flatten(f"{prefix}.{k}" if prefix else str(k), v, out)
    else:
        out[prefix] = data


class Config:
    """Read-only, merged view of config.yaml + .env + environment variables."""

    def __init__(self, values: dict[str, Any]):
        self._values = values

    @classmethod
    def load(
        cls,
        config_yaml_path: str | Path = "config/config.yaml",
        dotenv_path: str | Path = ".env",
    ) -> "Config":
        yaml_path = Path(config_yaml_path)
        yaml_data: dict[str, Any] = {}
        if yaml_path.exists():
            loaded = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
            if loaded:
                yaml_data = loaded

        flat: dict[str, Any] = {}
        _flatten("", yaml_data, flat)

        dotenv_values = _parse_dotenv(Path(dotenv_path))
        flat.update(dotenv_values)

        # Real environment variables take final precedence.
        for key in list(flat.keys()):
            env_key = key.upper().replace(".", "_")
            if env_key in os.environ:
                flat[key] = os.environ[env_key]

        return cls(flat)

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def require(self, key: str) -> Any:
        if key not in self._values or self._values[key] in (None, ""):
            raise KeyError(f"Required configuration key '{key}' is missing.")
        return self._values[key]

    def as_dict(self) -> dict[str, Any]:
        return dict(self._values)
