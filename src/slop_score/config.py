"""Configuration loading from ``.slop-score.toml`` or ``[tool.slop-score]``.

Example::

    fail_above = 40
    disable = ["em-dash"]
    allow = ["robust", "leverage"]

    [detectors.hedging]
    weight = 0.2
    max_per_100_words = 3.0

    [detectors.stock-phrases]
    extra = [{ pattern = "move the needle", suggestion = "Say what improves." }]
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .detectors import ConfigError, Detector, available_detectors

CONFIG_FILENAME = ".slop-score.toml"
PYPROJECT_TABLE = "slop-score"

_TOP_LEVEL_KEYS = {"fail_above", "disable", "allow", "detectors"}


@dataclass(slots=True)
class DetectorConfig:
    enabled: bool = True
    weight: float | None = None
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Config:
    """Resolved configuration. The default instance means "built-in behaviour"."""

    fail_above: float | None = None
    disable: set[str] = field(default_factory=set)
    allow: set[str] = field(default_factory=set)
    detectors: dict[str, DetectorConfig] = field(default_factory=dict)
    source: Path | None = None

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], *, source: Path | None = None) -> Config:
        where = f" in {source}" if source else ""
        unknown = set(data) - _TOP_LEVEL_KEYS
        if unknown:
            raise ConfigError(f"unknown config key(s){where}: {', '.join(sorted(unknown))}")

        fail_above = data.get("fail_above")
        if fail_above is not None and not isinstance(fail_above, int | float):
            raise ConfigError(f"'fail_above' must be a number{where}")

        disable = _string_list(data.get("disable", []), "disable", where)
        allow = {
            " ".join(a.lower().split()) for a in _string_list(data.get("allow", []), "allow", where)
        }

        detectors: dict[str, DetectorConfig] = {}
        raw_detectors = data.get("detectors", {})
        if not isinstance(raw_detectors, Mapping):
            raise ConfigError(f"'detectors' must be a table{where}")
        for det_id, table in raw_detectors.items():
            if not isinstance(table, Mapping):
                raise ConfigError(f"[detectors.{det_id}] must be a table{where}")
            options = dict(table)
            enabled = options.pop("enabled", True)
            weight = options.pop("weight", None)
            if not isinstance(enabled, bool):
                raise ConfigError(f"[detectors.{det_id}] 'enabled' must be true or false{where}")
            if weight is not None and not isinstance(weight, int | float):
                raise ConfigError(f"[detectors.{det_id}] 'weight' must be a number{where}")
            detectors[det_id] = DetectorConfig(enabled, weight, options)

        return cls(
            fail_above=float(fail_above) if fail_above is not None else None,
            disable=set(disable),
            allow=allow,
            detectors=detectors,
            source=source,
        )

    def build_detectors(
        self,
        registry: Mapping[str, type[Detector]] | None = None,
        *,
        only: set[str] | None = None,
        extra_disable: set[str] | None = None,
    ) -> list[Detector]:
        """Instantiate the enabled detectors in registry order."""
        registry = available_detectors() if registry is None else registry
        disabled = self.disable | (extra_disable or set())
        referenced = disabled | set(self.detectors) | (only or set())
        unknown = referenced - set(registry)
        if unknown:
            raise ConfigError(
                f"unknown detector id(s): {', '.join(sorted(unknown))} "
                f"(available: {', '.join(registry)})"
            )
        built: list[Detector] = []
        for det_id, cls in registry.items():
            settings = self.detectors.get(det_id, DetectorConfig())
            if det_id in disabled or not settings.enabled:
                continue
            if only is not None and det_id not in only:
                continue
            built.append(cls(weight=settings.weight, **settings.options))
        return built


def _string_list(value: Any, key: str, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"'{key}' must be a list of strings{where}")
    return value


def load_config(path: str | Path) -> Config:
    """Load a config file. ``pyproject.toml`` files are read from ``[tool.slop-score]``."""
    path = Path(path)
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc
    if path.name == "pyproject.toml":
        data = data.get("tool", {}).get(PYPROJECT_TABLE, {})
    return Config.from_mapping(data, source=path)


def find_config(start: str | Path | None = None) -> Path | None:
    """Search *start* and its parents for a config file.

    A ``.slop-score.toml`` wins over ``pyproject.toml`` in the same directory,
    and a ``pyproject.toml`` only counts if it has a ``[tool.slop-score]`` table.
    """
    current = Path(start or Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    for directory in (current, *current.parents):
        candidate = directory / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            try:
                with pyproject.open("rb") as fh:
                    data = tomllib.load(fh)
            except (OSError, tomllib.TOMLDecodeError):
                continue
            if PYPROJECT_TABLE in data.get("tool", {}):
                return pyproject
    return None
