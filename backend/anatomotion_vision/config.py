"""Load `config/default.yaml`, optionally merged with a user override file."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "default.yaml"


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(override_path: Path | None = None) -> dict[str, Any]:
    config = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text()) or {}
    if override_path is not None:
        config = _merge(config, yaml.safe_load(override_path.read_text()) or {})
    return config
