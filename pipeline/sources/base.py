import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..paths import RAW


def store_raw(source: str, name: str, payload: Any, url: str, root: Path | None = None) -> Path:
    """Speichert eine Antwort unverändert, zusammen mit URL und Downloadzeitpunkt.

    Die Daten selbst werden nie verändert (Bedingung der Parlamentsdienste).
    Der Downloadzeitpunkt wird bis in die Website weitergereicht.
    root: anderer Ordner statt data/raw, z. B. für die Nachkontrolle (monitor recheck), die
    neben den Rohdaten ablegt und nie hinein schreibt.
    """
    downloaded_at = datetime.now(UTC).isoformat(timespec="seconds")
    target = (RAW if root is None else root) / source / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    envelope = {"url": url, "downloaded_at": downloaded_at, "payload": payload}
    target.write_text(json.dumps(envelope, ensure_ascii=False, indent=1), encoding="utf-8")
    return target
