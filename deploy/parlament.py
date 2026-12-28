"""Ist die Schnittstelle der Parlamentsdienste in Betrieb? (`python3 -m deploy parlament`)

Vom 24.12.2026 an antwortete ws.parl.ch über die Feiertage mit 403 und einer Hinweisseite
(«Wir sind im 2027 wieder erreichbar»), und jeder Zeitplan endete rot. Darum fragt der Zeitplan
(und die Nachkontrolle) zuerst hier nach und lässt den Abruf aus, solange die Schnittstelle nicht
läuft. Adresse, Muster und Wartezeiten: config/stoerungen.yaml, Block parlament. Ablauf:
docs/betrieb.md, «Schnittstelle der Parlamentsdienste abgeschaltet».

- an: antwortet. Auch eine Ablehnung ohne Hinweisseite gilt als «an» (die Anfrage hier trägt
  keinen Schlüssel): Ein falscher Schlüssel oder eine Sperre macht den Abruf danach rot wie bisher.
- abgeschaltet: Hinweisseite der Parlamentsdienste (parlament.notice).
- nicht_erreichbar: nach mehreren Versuchen keine Verbindung oder HTTP 5xx.

Nur Standardbibliothek, kein API-Schlüssel, endet immer mit Exit 0.
"""

from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.client import HTTPException

ON, OFF, DOWN = "an", "abgeschaltet", "nicht_erreichbar"
SCOPE = "parlament"
REASON = "parlament_pause"
LABELS = {
    OFF: "abgeschaltet, Abruf pausiert",
    DOWN: "nicht erreichbar, Abruf pausiert",
}
MESSAGES = {
    ON: "Schnittstelle der Parlamentsdienste antwortet.",
    OFF: "Die Parlamentsdienste haben die Schnittstelle abgeschaltet: kein Abruf, die Website "
    "behält den letzten Stand. Der erste feste Termin nach der Rückkehr holt ihn nach.",
    DOWN: "Schnittstelle der Parlamentsdienste nicht erreichbar: kein Abruf, die Website behält "
    "den letzten Stand. Der nächste feste Termin versucht es wieder.",
}
MAX_BYTES = 200_000


def fetch(url: str, timeout: float) -> tuple[int, str]:
    """HTTP-Status und Text der Antwort; OSError oder HTTPException ohne Antwort."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as res:
            return res.status, res.read(MAX_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(MAX_BYTES).decode("utf-8", "replace")


def state(
    cfg: dict,
    get: Callable[[str, float], tuple[int, str]] = fetch,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    s = cfg["parlament"]
    for attempt in range(int(s["tries"])):
        if attempt:
            sleep(float(s["wait_seconds"]))
        try:
            status, text = get(s["url"], float(s["timeout_seconds"]))
        except (OSError, HTTPException):
            continue
        if status >= 400 and any(re.search(p, text) for p in s["notice"]):
            return OFF
        if status < 500:
            return ON
    return DOWN


def befunde(result: str, pause: str = "") -> list[dict]:
    """Befunde für den Job «Störungen»: Hinweis (Klasse C, ein Issue) oder ok, das ihn schliesst.

    pause: Bereich, dessen Lauf hier ausfällt. Ohne eigenen Befund gälte der grüne Job als ok und
    schlösse eine offene Störung dieses Bereichs, obwohl nichts geprüft wurde.
    """
    on = result == ON
    out = [
        {
            "scope": SCOPE,
            "state": "ok" if on else "hint",
            "reason": REASON,
            "label": "" if on else LABELS[result],
            "details": [],
        }
    ]
    if pause and not on:
        out.append(
            {
                "scope": pause,
                "state": "pause",
                "reason": REASON,
                "label": f"Schnittstelle der Parlamentsdienste {LABELS[result].split(',')[0]}",
                "details": [],
                "no_retry": "der nächste Lauf holt es nach",
            }
        )
    return out
