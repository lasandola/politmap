from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .paths import CONFIG


@dataclass(frozen=True)
class Rules:
    version: str
    raw: dict[str, Any]

    def get(self, *keys: str) -> Any:
        value: Any = self.raw
        for key in keys:
            value = value[key]
        return value


def load_rules(path: Path = CONFIG / "rules.yaml") -> Rules:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Rules(version=str(raw["version"]), raw=raw)
