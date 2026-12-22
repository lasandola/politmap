"""Kleiner Snapshot mit erfundenen Geschäften im Format von ws.parl.ch, für die Texttests."""

import json
from pathlib import Path

# «Heute» in Tests mit der Fixture fixed_today (tests/conftest.py)
TODAY = "2026-12-20"

INITIAL = {
    "de": (
        "<h2><strong>Medienmitteilung des Bundesrates vom 05.06.2026</strong></h2>"
        "<p>Der Bundesrat hat am 5. Juni 2026 die Botschaft zur Änderung des Testgesetzes "
        "verabschiedet.</p><p>Künftig sollen Gemeinden für Prüfungen bis zu 1'500 Franken "
        "pro Jahr erhalten. Der Bund rechnet mit Kosten von 2,5 Millionen Franken.</p>"
        "<p>Für die Bewilligung ist das&nbsp;Bundesamt für Tests zuständig.</p>"
    ),
    "fr": (
        "<p>Le Conseil fédéral a adopté le 5 juin 2026 le message relatif à la modification "
        "de la loi sur les tests.</p><p>À l’avenir, les communes recevront jusqu’à 1500 francs "
        "par an. La Confédération table sur des coûts de 2,5 millions de francs.</p>"
    ),
    "it": (
        "<p>Il 5 giugno 2026 il Consiglio federale ha adottato il messaggio concernente la "
        "modifica della legge sui test.</p><p>In futuro i Comuni riceveranno fino a 1500 "
        "franchi all'anno. La Confederazione prevede costi di 2,5 milioni di franchi.</p>"
    ),
}
TITLES = {
    "de": "Testgesetz. Änderung",
    "fr": "Loi sur les tests. Modification",
    "it": "Legge sui test. Modifica",
}
TYPE = {
    "de": ("BRG", "Geschäft des Bundesrats"),
    "fr": ("OCF", "Objet du Conseil fédéral"),
    "it": ("OCF", "Oggetto del Consiglio federale"),
}


def business(bid: int, lang: str, initial: str | None = None) -> dict:
    abbr, name = TYPE[lang]
    return {
        "id": bid,
        "number": "26.999",
        "type": {"key": "GESCHAEFTDESBUNDESRA", "name": name, "abbreviation": abbr},
        "title": TITLES[lang],
        "texts": None,
        "response": None,
        "businessSummary": {
            "initialSituation": initial if initial is not None else INITIAL[lang],
            "proceedings": "<p>Debatte: Nationalrätin Muster sagte etwas.</p>",
        },
        "authors": {"canton": None, "organ": [], "assemblyMembers": []},
        "indexing": {
            "topics": [
                {"topic": {"key": "1231010", "name": "Landwirtschaft"}},
                {"topic": {"key": "1231025", "name": "Wirtschaft"}},
            ]
        },
    }


def write_snapshot(
    root: Path,
    bid: int = 20269999,
    stamp: str = "20261206T120000Z",
    initial_de: str | None = None,
    council: str = "nr",
    session: int = 5216,
) -> Path:
    """Legt raw/parl_ws/<rat>/session_<id>/<stamp>/ mit einem Geschäft und Einzelstimmen an."""
    folder = root / "parl_ws" / council / f"session_{session}" / stamp
    (folder / "businesses").mkdir(parents=True, exist_ok=True)
    for lang in ("de", "fr", "it"):
        initial = initial_de if (lang == "de" and initial_de is not None) else None
        envelope = {
            "url": f"https://ws.parl.ch/api/v1/businesses/{bid}?lang={lang}",
            "downloaded_at": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T12:00:0"
            f"{('de', 'fr', 'it').index(lang)}+00:00",
            "payload": business(bid, lang, initial),
        }
        (folder / "businesses" / f"{bid}_{lang}.json").write_text(
            json.dumps(envelope, ensure_ascii=False), encoding="utf-8"
        )
    (folder / "votings").mkdir(exist_ok=True)
    votings = {
        "payload": {
            "content": [
                {"assemblyMember": {"lastName": "Muster", "firstName": "Anna"}},
                {"assemblyMember": {"lastName": "Beispiel", "firstName": "Beat"}},
            ]
        }
    }
    (folder / "votings" / "1_p000.json").write_text(json.dumps(votings), encoding="utf-8")
    return folder
