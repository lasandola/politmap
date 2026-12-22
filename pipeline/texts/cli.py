"""Unterbefehl `monitor texts …`: KI-Texte erzeugen, prüfen und vergleichen.

Ohne Polars und DuckDB auch als `python -m pipeline.texts …` (Rechner ohne AVX2).
Anleitung: docs/texte-lokal.md
"""

import argparse
import copy
import json
import re
from collections import Counter
from pathlib import Path

from ..paths import RAW
from . import compare, reasons, store, vertrag
from . import run as runner
from .budget import Budget
from .checks import apply_rule_checks
from .llm import make_client
from .settings import TEXT_KINDS, load_text_settings
from .source import find_snapshots, load_sources
from .topics import load_topic_fields


def register(sub: argparse._SubParsersAction) -> None:
    texts = sub.add_parser("texts", help="KI-Texte pro Geschäft (Anleitung: docs/texte-lokal.md)")
    actions = texts.add_subparsers(dest="texts_command", required=True)

    dl = actions.add_parser("download", help="Rohdaten-Snapshots aus den GitHub-Releases laden")
    dl.add_argument("--council", choices=["nr", "sr", "all"], default="all")
    scope = dl.add_mutually_exclusive_group()
    scope.add_argument(
        "--session", type=int, help="Session-ID, z. B. 5216 (aus dem neusten passenden Release)"
    )
    scope.add_argument(
        "--legislature", type=int, help="alle Sessionen der Legislatur, z. B. 52 (Release leg52)"
    )

    models = actions.add_parser("models", help="Modelle eines Servers anzeigen (Verbindungstest)")
    models.add_argument("--endpoint", default="lmstudio")

    def selection(p: argparse.ArgumentParser) -> None:
        p.add_argument("--snapshot", type=Path, action="append", help="Snapshot-Ordner")
        p.add_argument(
            "--session", type=int, help="nur Geschäfte mit Abstimmungen in dieser Session (NR+SR)"
        )
        p.add_argument("--ids", help="Geschäfte, mit Komma getrennt, z. B. 20260046 oder 26.046")
        p.add_argument("--limit", type=int, help="höchstens so viele Geschäfte")
        p.add_argument(
            "--set", help="Prüfsatz aus config/texts.yaml (evaluation_sets), z. B. pruefsatz"
        )

    gen = actions.add_parser("generate", help="Belegliste und Texte erzeugen")
    selection(gen)
    gen.add_argument("--model", help="Schlüssel aus config/texts.yaml (Standard: defaults.writer)")
    gen.add_argument("--force", action="store_true", help="ungeprüfte Texte neu erzeugen")
    gen.add_argument("--no-lms", action="store_true", help="Modell nicht selbst in LM Studio laden")

    ai = actions.add_parser("check-ai", help="KI-Prüfung mit einem zweiten Modell")
    selection(ai)
    ai.add_argument("--model", help="Schlüssel aus config/texts.yaml (Standard: defaults.checker)")
    ai.add_argument("--force", action="store_true", help="auch bereits geprüfte Texte")
    ai.add_argument("--no-lms", action="store_true")

    chk = actions.add_parser("check", help="Regelbasierte Prüfungen erneut ausführen")
    selection(chk)
    chk.add_argument(
        "--files",
        nargs="+",
        type=Path,
        metavar="DATEI",
        help="nur diese Dateien content/businesses/<id>.yaml, ohne Rohdaten (Befunde aus Zitaten, "
        "Namen und Begriffen bleiben aus dem letzten Lauf); geschrieben wird nur, wenn sich "
        "Befunde oder Status ändern (Workflow KI-Texte, docs/texte.md)",
    )
    chk.add_argument(
        "--summary", type=Path, help="nur mit --files: Zusammenfassung (Markdown) in diese Datei"
    )

    tidy = actions.add_parser(
        "ai-tidy",
        help="Gespeicherte Befunde der KI-Prüfung nach ihrer Begründung neu einteilen "
        "(ohne Sprachmodell, docs/texte.md «Begründung der KI-Prüfung»)",
    )
    tidy.add_argument("--content", type=Path, default=store.CONTENT, help="Ordner mit den Texten")
    tidy.add_argument("--dry-run", action="store_true", help="nur zählen, nichts schreiben")
    tidy.add_argument("--json", type=Path, help="Ergebnis zusätzlich als JSON-Datei")

    run = actions.add_parser(
        "run", help="Lauf für einen Pull Request: erzeugen, KI-Prüfung, Prüfungen, Zusammenfassung"
    )
    selection(run)
    run.add_argument("--writer", help="Schlüssel (Standard: defaults.writer)")
    run.add_argument("--checker", help="Schlüssel (Standard: defaults.checker)")
    run.add_argument("--summary", type=Path, help="Zusammenfassung (Markdown) in diese Datei")
    run.add_argument(
        "--publishable",
        type=Path,
        help="Liste (JSON) der Geschäfte, die direkt online dürfen (K18), in diese Datei",
    )
    run.add_argument("--force", action="store_true", help="ungeprüfte Texte neu erzeugen")
    run.add_argument(
        "--replace-writer",
        action="store_true",
        help="auch fehlerfreie Texte eines anderen Modells neu schreiben",
    )
    run.add_argument("--no-lms", action="store_true")
    run.add_argument(
        "--deadline",
        type=float,
        metavar="UNIX_SEKUNDEN",
        help="Zeitdeckel: kein neues Geschäft, wenn die Zeit bis zu dieser Frist nicht mehr "
        "für eines reicht (Workflow: jetzt + budget.max_minutes_per_run). Ohne: kein Zeitdeckel",
    )
    run.add_argument(
        "--recheck",
        action="store_true",
        help="nur KI-Prüfung neu für Geschäfte, die in de durch einen KI-Befund gesperrt sind, "
        "ohne Eingriff von Hand und mit älterer Prompt-Version (keine Texte, keine Korrektur; "
        "nicht mit --set, --rewrite, --regenerate, --translate, --force, --replace-writer)",
    )
    forced = run.add_mutually_exclusive_group()
    forced.add_argument(
        "--rewrite",
        metavar="TEXTARTEN",
        help="nur mit --ids: diese gesperrten Textarten jetzt neu schreiben, z. B. "
        "summary,summaryEasy (auch nach einem früheren Neuschreiben, nie mit Eingriff)",
    )
    forced.add_argument(
        "--regenerate",
        action="store_true",
        help="nur mit --ids: Geschäfte von Grund auf neu schreiben (löscht review.kinds, "
        "review.status unreviewed, Verlauf bleibt)",
    )
    forced.add_argument(
        "--translate",
        metavar="TEXTARTEN",
        help="nur mit --ids: fr und it dieser Textarten aus der deutschen Fassung von Hand neu "
        "übersetzen, soweit älter als die letzte Bearbeitung in de, und nur sie prüfen, z. B. "
        "summary (de bleibt, von Hand bearbeitetes fr oder it bleibt; Exit ungleich 0, wenn "
        "ein Auftrag nicht fertig wird)",
    )

    actions.add_parser("status", help="Übersicht über content/businesses/")

    actions.add_parser(
        "vertrag",
        help="Vertragsdatei für Zugang und Editor aus config/texts.yaml erzeugen "
        "(deploy/redaktion/ki-vertrag.json, docs/inhalte.md)",
    )

    dash = actions.add_parser(
        "dashboard", help="Daten für das Dashboard KI-Texte (JSON, nur hinter dem Login)"
    )
    dash.add_argument(
        "--export", type=Path, required=True, help="Ordner mit den Exporten <rat>-<session>.json"
    )
    dash.add_argument("--out", type=Path, required=True, help="Ziel (JSON)")
    dash.add_argument("--raw", type=Path, help="Rohdaten (Ordner mit parl_ws/), optional")
    dash.add_argument("--content", type=Path, default=store.CONTENT, help=argparse.SUPPRESS)
    dash.add_argument(
        "--legislature",
        type=int,
        help="nur diese Legislatur (Standard: von der ersten mit einer Datei unter "
        "content/businesses/ bis zur neusten in Export und Rohdaten)",
    )
    dash.add_argument("--commit", help="Stand von main (Standard: git rev-parse --short HEAD)")
    dash.add_argument(
        "--sources",
        type=Path,
        help="Ordner für den amtlichen Text zum Markieren von Belegen: <session>.json pro "
        "Session, nur Geschäfte mit Datei, nur de (braucht --raw, nur hinter dem Login)",
    )
    dash.add_argument(
        "--details",
        type=Path,
        help="Ordner für Sätze, Belege und Befunde: <session>.json pro Session; --out ist dann "
        "nur die Übersicht (ohne Angabe alles in --out, nur hinter dem Login)",
    )

    draft = actions.add_parser(
        "apply-draft", help="Entwurf aus dem Dashboard KI-Texte übernehmen (Freigabe von Hand)"
    )
    draft.add_argument("draft", type=Path, help="Entwurf (JSON) aus /redaktion/api/publish")
    draft.add_argument("--summary", type=Path, help="Zusammenfassung (Markdown) in diese Datei")
    draft.add_argument(
        "--raw", type=Path, default=RAW, help="Rohdaten (für Zitate und Namen), Standard data/raw"
    )
    draft.add_argument("--content", type=Path, default=store.CONTENT, help=argparse.SUPPRESS)
    draft.add_argument(
        "--translate-out",
        type=Path,
        help="Übersetzungsaufträge (JSON-Liste number, session, kinds) in diese Datei, leer [] "
        "ohne Auftrag",
    )

    topics = actions.add_parser("topics", help="Themenfelder der Geschäfte (regelbasiert)")
    selection(topics)

    cmp_ = actions.add_parser("compare", help="Blindvergleich mehrerer Modelle")
    selection(cmp_)
    cmp_.add_argument(
        "--models",
        help="Schlüssel mit Komma, z. B. gemma-4-31b,qwen-27b-api; Prüfer je Modell mit "
        "Doppelpunkt: gemma-4-31b:mistral-small-4",
    )
    cmp_.add_argument("--checker", help="Prüfer für alle Modelle (Standard: defaults.checker)")
    cmp_.add_argument("--no-check", action="store_true", help="ohne KI-Prüfung (nur Regeln)")
    cmp_.add_argument("--n", type=int, help="Anzahl Geschäfte (Standard: defaults.compare_sample)")
    cmp_.add_argument("--seed", type=int, help="Zufallszahl (Standard: defaults.compare_seed)")
    cmp_.add_argument("--no-lms", action="store_true")

    mess = actions.add_parser(
        "messung", help="KI-Prüfung an Texten mit eingebauten Fehlern messen (Messsatz)"
    )
    selection(mess)
    mess.add_argument(
        "--content", type=Path, default=store.CONTENT, help="Ordner mit den Texten (Grundlage)"
    )
    mess.add_argument(
        "--configs",
        default="produktion:kimi-k2.6",
        help="Einstellungen <produktion|eng|kandidat>:<Modell> mit Komma",
    )
    mess.add_argument("--max-chf", type=float, default=3.0, help="Kostendeckel über alle")
    mess.add_argument(
        "--per-language", type=int, default=2, help="Fehler pro Sprache (0: nur nachprüfen)"
    )
    mess.add_argument(
        "--languages",
        help="nur diese Sprachen mit Komma, z. B. de (die Ausgangssprache muss dabei sein)",
    )
    mess.add_argument("--out", type=Path, help="Ordner für Bericht und Einzelheiten")
    mess.add_argument("--summary", type=Path, help="Bericht zusätzlich in diese Datei")
    mess.add_argument("--dry-run", action="store_true", help="nur die eingebauten Fehler zeigen")

    probe = actions.add_parser(
        "vorlagen-probe",
        help="Kurzbeschrieb pro Vorlage und Artikel: Probelauf, mit --content Inhalte "
        "(docs/texte.md)",
    )
    probe.add_argument(
        "--session",
        type=int,
        action="append",
        help="Session-ID, z. B. 5216 (mehrfach möglich; ohne: alle Sessionen der Rohdaten mit "
        "Abstimmungen zum Geschäft)",
    )
    probe.add_argument(
        "--business", action="append", required=True, help="Geschäftsnummer, z. B. 26.051"
    )
    probe.add_argument("--out", type=Path, required=True, help="Ordner für Ergebnis und Rohdaten")
    probe.add_argument(
        "--content",
        type=Path,
        help="Inhalte schreiben (z. B. content/vorlagen): übersetzt, Deckel content.max_chf",
    )
    probe.add_argument("--snapshot", type=Path, action="append", help="Snapshot-Ordner")
    mode = probe.add_mutually_exclusive_group()
    mode.add_argument(
        "--fetch-only", action="store_true", help="nur Bulletin und Entwürfe laden, kein Modell"
    )
    mode.add_argument(
        "--dry-run", action="store_true", help="laden und Kosten schätzen, kein Modell"
    )
    probe.add_argument(
        "--offline",
        action="store_true",
        help="kein Abruf: Rohdaten aus <out>/raw (nach --fetch-only)",
    )

    res = actions.add_parser("compare-result", help="Schlüssel auflösen und Bewertungen auswerten")
    res.add_argument("--run", type=Path, required=True, help="Ordner unter data/texts/compare/")
    res.add_argument("--ratings", type=Path, required=True, help="heruntergeladene Bewertungen")


def _selection(args, settings) -> runner.Selection:
    return runner.select(
        settings,
        snapshots=args.snapshot,
        session=getattr(args, "session", None),
        ids=args.ids,
        limit=getattr(args, "limit", None),
        set_name=getattr(args, "set", None),
    )


def _generate(args, settings) -> None:
    sel = _selection(args, settings)
    writer = settings.model(args.model or settings.default("writer"))
    budget = settings.new_budget()
    names = runner.names_for(sel.snapshots, settings)
    runner.generate_many(sel, settings, writer, budget, names, args.force, args.no_lms)
    _cost_line(budget)


def _check_ai(args, settings) -> None:
    sel = _selection(args, settings)
    checker = settings.model(args.model or settings.default("checker"))
    budget = settings.new_budget()
    names = runner.names_for(sel.snapshots, settings)
    runner.check_ai_many(sel, settings, checker, budget, names, args.force, args.no_lms)
    _cost_line(budget)


def _cost_line(budget: Budget) -> None:
    if budget.per_model:
        print(f"Kosten (geschätzt): CHF {budget.spent:.4f}")
    if budget.reached:
        print(
            "Kostendeckel erreicht (budget.max_chf_per_run). Erneut starten macht mit den "
            "offenen Geschäften weiter (docs/texte.md, Kostendeckel)."
        )


def _canonical(record: dict) -> str:
    """Inhalt einer Datei zum Vergleich, die Befunde unter checks.rules ohne Reihenfolge (ohne
    Rohdaten stehen die Befunde aus dem letzten Lauf vorne, sonst in der Folge der Regeln)."""
    checks = dict(record.get("checks") or {})
    checks["rules"] = sorted(
        json.dumps(x, sort_keys=True, ensure_ascii=False, default=str)
        for x in checks.get("rules") or []
    )
    return json.dumps({**record, "checks": checks}, sort_keys=True, ensure_ascii=False, default=str)


def check_files(paths: list[Path], settings, content: Path | None = None) -> list[dict]:
    """`check --files`: Regelbefunde genau dieser Dateien neu rechnen, ohne Rohdaten (Workflow
    KI-Texte: Befunde mit dem Code des neusten main, wenn sich Regeln oder Code seit dem Start
    des Laufs geändert haben, Entscheid vom 17.12.2026). Wie `check` ohne Auswahl bleiben die
    Befunde der SOURCE_CHECKS aus dem letzten Lauf stehen. Geschrieben wird eine Datei nur, wenn
    sich danach mehr als die Reihenfolge der Befunde ändert. Zuerst werden alle Pfade geprüft:
    nur bestehende Dateien <content>/<id>.yaml mit passender id, sonst Abbruch ohne Schreiben.
    Ergebnis: die geschriebenen Dateien mit Nummer und Status vorher und nachher."""
    folder = (content or store.CONTENT).resolve()
    records = []
    for path in dict.fromkeys(Path(p) for p in paths):
        if (
            not re.fullmatch(r"[0-9]+\.yaml", path.name)
            or path.resolve().parent != folder
            or not path.is_file()
        ):
            raise SystemExit(
                f"--files: nur bestehende Dateien content/businesses/<id>.yaml: {path}"
            )
        record = store.read(path)
        if not isinstance(record, dict) or str(record.get("id")) != path.stem:
            raise SystemExit(f"--files: id in der Datei passt nicht zum Namen: {path}")
        records.append(record)
    changed = []
    for record in records:
        before = copy.deepcopy(record)
        apply_rule_checks(record, settings)
        if _canonical(before) == _canonical(record):
            continue
        store.write(record, folder)
        changed.append(
            {
                "id": record["id"],
                "number": record.get("number") or str(record["id"]),
                "before": (before.get("checks") or {}).get("status"),
                "after": record["checks"]["status"],
            }
        )
    return changed


def _check_files(args, settings) -> None:
    if args.snapshot or args.session or args.ids or args.limit or args.set:
        raise SystemExit("--files nicht zusammen mit --snapshot, --session, --ids, --limit, --set")
    changed = check_files(args.files, settings)
    total = len(set(args.files))
    if changed:
        lines = [f"Befunde nachgeführt in {len(changed)} von {total} Dateien (ohne Rohdaten):"]
        lines += [f"- {x['number']}: Prüfung {x['before']} → {x['after']}" for x in changed]
    else:
        lines = [f"Befunde aktuell, keine Datei geändert ({total} geprüft)."]
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print({"nachgeführt": len(changed), "unverändert": total - len(changed)})


def _check(args, settings) -> None:
    if args.files is not None:
        _check_files(args, settings)
        return
    if args.summary:
        raise SystemExit("--summary nur mit --files")
    if args.session or args.ids or args.limit or args.set:
        sel = _selection(args, settings)
        names = runner.names_for(sel.snapshots, settings)
        print(dict(runner.check_rules(sel, settings, names)) or "Keine Texte in der Auswahl")
        return
    snapshots = args.snapshot or find_snapshots()
    sources = (
        load_sources(snapshots, settings.languages, settings.source_fields) if snapshots else {}
    )
    names = runner.names_for(snapshots, settings) if snapshots else None
    counts: Counter = Counter()
    for _, record in store.all_records():
        src = sources.get(record["id"])
        apply_rule_checks(record, settings, src, names if src else None)
        store.write(record)
        counts[record["checks"]["status"]] += 1
        if src is None:
            counts["ohne Rohdaten (Zitate, Namen und deutsche Wörter aus dem letzten Lauf)"] += 1
    print(dict(counts) or "Keine Dateien in content/businesses/")


def _ai_tidy(args, settings) -> None:
    """Befunde und Hinweise der KI-Prüfung in den gespeicherten Dateien nach ihrer Begründung
    einteilen (reasons.tidy_folder), Status neu, Hashes der Prüfung unverändert."""
    result = reasons.tidy_folder(args.content, settings, write=not args.dry_run)
    t = result["totals"]
    verb = "würde ändern" if args.dry_run else "geändert"
    print(
        f"ai-tidy ({verb}): {result['businesses']} Geschäfte; Befunde: {t['findingsOk']} "
        f"verworfen (Urteil ok im letzten Satz der Begründung, nach checks.ai.dismissed), "
        f"{t['findingsUnclear']} ai_unclear (sperren weiter); Hinweise: {t['notesOk']} "
        f"verworfen, {t['notesUnclear']} ai_unclear"
    )
    for x in result["released"]:
        before = ", ".join(x["before"]) or "nichts"
        print(f"- {x['number']}: erscheint {', '.join(x['after'])} (vorher {before})")
    if result["clearedBase"]:
        base = settings.base_language
        print(f"ohne Befund der KI-Prüfung in {base}: {', '.join(result['clearedBase'])}")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def _kinds_option(value: str | None, flag: str) -> tuple[str, ...] | None:
    """Textarten mit Komma, je einmal, in der Folge von TEXT_KINDS; None ohne Angabe."""
    if value is None:
        return None
    kinds = [x.strip() for x in value.split(",") if x.strip()]
    unknown = [k for k in kinds if k not in TEXT_KINDS]
    if not kinds or unknown or len(set(kinds)) != len(kinds):
        raise SystemExit(f"{flag}: Textarten mit Komma, je einmal aus {', '.join(TEXT_KINDS)}")
    return tuple(k for k in TEXT_KINDS if k in kinds)


def _forced_kinds(args) -> tuple[tuple[str, ...] | None, tuple[str, ...] | None]:
    """--rewrite, --regenerate und --translate: nur mit --ids (ein Klick im Dashboard, ein
    Geschäft). Ergebnis: Textarten für --rewrite und für --translate."""
    if (args.rewrite is not None or args.regenerate or args.translate is not None) and not args.ids:
        raise SystemExit("--rewrite, --regenerate und --translate nur zusammen mit --ids")
    return _kinds_option(args.rewrite, "--rewrite"), _kinds_option(args.translate, "--translate")


def _run(args, settings) -> None:
    if args.recheck and (
        args.set
        or args.rewrite is not None
        or args.regenerate
        or args.translate is not None
        or args.force
        or args.replace_writer
    ):
        raise SystemExit(runner.RECHECK_EXCLUSIVE)
    rewrite, translate = _forced_kinds(args)
    if args.recheck:
        # Neuprüfung: erst die fälligen Geschäfte der Auswahl, dann --limit (docs/texte.md)
        full = runner.select(settings, snapshots=args.snapshot, session=args.session, ids=args.ids)
        sel = runner.select_recheck(full, settings, limit=args.limit)
    else:
        sel = _selection(args, settings)
    writer = settings.model(args.writer or settings.default("writer"))
    checker = settings.model(args.checker or settings.default("checker"))
    result = runner.run(
        settings,
        sel,
        writer,
        checker,
        force=args.force,
        no_lms=args.no_lms,
        replace_other_writer=args.replace_writer,
        regenerate=args.regenerate,
        rewrite=rewrite,
        deadline=args.deadline,
        translate=translate,
        recheck=args.recheck,
    )
    summary = runner.summary_markdown(result, settings)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(summary, encoding="utf-8")
        print(f"Zusammenfassung: {args.summary}")
    else:
        print(summary)
    if args.publishable:
        args.publishable.parent.mkdir(parents=True, exist_ok=True)
        data = runner.publishable(sel, settings)
        args.publishable.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Direkt veröffentlichbar: {len(data['publishable'])}, Liste: {args.publishable}")
    if result.error:
        raise SystemExit(f"Abbruch: {result.error}")
    if result.translate_failed:
        # --translate: Ein Auftrag scheiterte (keine gültige Antwort, Deckel, wartet); Fertiges
        # ist gespeichert und wird übernommen. Nichts fällig ist kein Fehler.
        raise SystemExit(
            "Übersetzung auf Klick nicht fertig: " + "; ".join(result.translate_failed)
        )


def _dashboard(args, settings) -> None:
    from . import dashboard

    if not args.export.is_dir():
        raise SystemExit(f"--export: Ordner fehlt: {args.export}")
    if args.sources is not None and args.raw is None:
        raise SystemExit("--sources braucht --raw (amtlicher Text aus den Rohdaten)")
    data, files = dashboard.build_with_sources(
        settings,
        args.export,
        raw=args.raw,
        content=args.content,
        legislature=args.legislature,
        commit=args.commit,
    )
    if not data["businesses"]:
        raise SystemExit("Keine Geschäfte gefunden: Exporte oder Rohdaten prüfen")
    if args.details is None:
        dashboard.write(data, args.out)
    else:
        overview, details = dashboard.split(data)
        dashboard.write(overview, args.out)
        dashboard.write_sources(details, args.details)
        print(f"Details: {len(details)} Dateien -> {args.details}")
    print(f"{dashboard.summary_line(data)} -> {args.out}")
    if args.sources is not None:
        paths = dashboard.write_sources(files, args.sources)
        n = sum(len(x["businesses"]) for x in files.values())
        print(f"Amtlicher Text: {n} Geschäfte in {len(paths)} Dateien -> {args.sources}")


def _apply_draft(args, settings) -> None:
    from . import review

    def jobs(items: list[dict]) -> None:
        # Für inhalte.yml: [{"number": "24.472", "session": 5216, "kinds": ["summary"]}]
        if args.translate_out:
            args.translate_out.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(items, ensure_ascii=False) + "\n"
            args.translate_out.write_text(text, encoding="utf-8")

    def fail(message: str) -> None:
        if args.summary:
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            args.summary.write_text(review.summary_markdown(review.Result(), message), "utf-8")
        jobs([])
        raise SystemExit(f"Entwurf nicht übernommen: {message}")

    try:
        draft = review.parse(review.load(args.draft), settings)
        sources, names = {}, None
        if draft:
            snapshots = find_snapshots(args.raw)
            if not snapshots:
                raise review.DraftError(f"keine Rohdaten unter {args.raw} (--raw)")
            sources = load_sources(
                snapshots, settings.languages, settings.source_fields, set(draft), glossary=False
            )
            names = runner.names_for(snapshots, settings)
        result = review.apply_draft(draft, settings, sources, names, args.content)
    except review.DraftError as e:
        fail(str(e))
        return
    text = review.summary_markdown(result)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(text, encoding="utf-8")
    jobs(result.translate)
    for line in review.commit_lines(result):
        print(line)
    print(f"Entwurf übernommen: {len(result.changes)} Änderungen, {len(result.written)} Dateien")
    if result.hard:
        print(f"Neue harte Befunde: {len(result.hard)} (siehe Zusammenfassung)")


def _status() -> None:
    rows = store.all_records()
    if not rows:
        print("Keine Dateien in content/businesses/")
        return
    for _, r in rows:
        ai = "KI-geprüft" if (r.get("checks") or {}).get("ai") else "ohne KI-Prüfung"
        writer = ((r.get("generated") or {}).get("writer") or {}).get("key")
        print(
            f"{r.get('number') or r['id']:>10}  {r['checks']['status']:<5} "
            f"{r['review']['status']:<15} {ai:<16} {writer}"
        )
    print(Counter((r["checks"]["status"], r["review"]["status"]) for _, r in rows))


def _topics(args, settings) -> None:
    sources = _selection(args, settings).sources
    fields = load_topic_fields()
    print(f"Themenfelder Version {fields.version}")
    for _, src in sorted(sources.items()):
        unknown = fields.unknown(src.official_topics)
        note = f"  UNBEKANNT: {unknown}" if unknown else ""
        print(f"{src.number:>10}  {', '.join(fields.fields_for(src.official_topics)) or '–'}{note}")


def _compare(args, settings) -> None:
    sel = _selection(args, settings)
    entries = [x.strip() for x in (args.models or "").split(",") if x.strip()]
    if len(entries) < 2:
        raise SystemExit("Mindestens zwei Modelle angeben, z. B. --models gemma-4-31b,qwen-27b-api")
    default_checker = None if args.no_check else (args.checker or settings.default("checker"))
    pairs = compare.pairs(settings, entries, default_checker)
    n = args.n or settings.default("compare_sample")
    seed = args.seed if args.seed is not None else settings.default("compare_seed")
    sources = sel.sources
    ids = sorted(sources) if args.ids else compare.sample_ids(sources, n, seed)
    chosen = {i: sources[i] for i in ids}
    run_dir = compare.new_run_dir()
    names = runner.names_for(sel.snapshots, settings)
    budget = settings.new_budget()
    print(f"Blindvergleich {run_dir.name}: {len(chosen)} Geschäfte, {[p.name for p in pairs]}")
    candidates = compare.run_pairs(
        pairs, chosen, settings, names, budget, run_dir, no_lms=args.no_lms
    )
    page, key = compare.write_run(run_dir, chosen, candidates, settings.languages, seed)
    _cost_line(budget)
    print(f"Bewertungsseite: {page}\nSchlüssel (erst nach der Bewertung öffnen): {key}")
    # Ohne einen einzigen Text ist der Vergleich wertlos: Lauf rot statt grün (Probelauf
    # 11.12.2026 lief mit lauter abgelehnten Modellnamen grün durch).
    if not any(
        r.get("texts") and not r.get("error") for c in candidates.values() for r in c.values()
    ):
        raise SystemExit("Kein Modell lieferte einen Text: Endpunkt und Modellnamen prüfen.")


def _messung(args, settings) -> None:
    from . import evaluate

    if settings.max_chf_per_run is not None and args.max_chf > settings.max_chf_per_run:
        raise SystemExit(
            f"--max-chf {args.max_chf} über budget.max_chf_per_run ({settings.max_chf_per_run})"
        )
    sel = _selection(args, settings)
    configs = [] if args.dry_run else evaluate.parse_configs(settings, args.configs)
    text = evaluate.run(
        settings,
        sel.sources,
        sel.label,
        args.content,
        configs,
        args.max_chf,
        per_language=args.per_language,
        out_dir=args.out,
        dry_run=args.dry_run,
        languages=[x.strip() for x in args.languages.split(",") if x.strip()]
        if args.languages
        else None,
    )
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(text, encoding="utf-8")
    print(text)


def _compare_result(args) -> None:
    ratings = json.loads(args.ratings.read_text(encoding="utf-8"))
    report = compare.summarize(args.run, ratings)
    (args.run / "ergebnis.md").write_text(report, encoding="utf-8")
    print(report)


def _vorlagen_probe(args, settings) -> None:
    from . import vorlagen

    numbers = list(dict.fromkeys(x.strip() for x in args.business if x.strip()))
    bad = [n for n in numbers if not re.fullmatch(r"\d{2}\.\d{3,4}", n)]
    if bad or not numbers:
        raise SystemExit("--business: Geschäftsnummern wie 26.051")
    try:
        result = vorlagen.run_probe(
            settings,
            args.session or None,
            numbers,
            args.out,
            content=args.content,
            snapshots=args.snapshot,
            offline=args.offline,
            fetch_only=args.fetch_only,
            dry_run=args.dry_run,
        )
    except vorlagen.ProbeError as e:
        raise SystemExit(f"Probelauf: {e}") from e
    for number, e in result.estimate.items():
        print(
            f"{number}: {e['drafts']} Vorlagen, {e['articles']} Artikel, Schätzung CHF "
            f"{e['expectedChf']:.4f} (Schreiben höchstens {e['worstCaseWriteChf']:.4f}, "
            f"mit Prüfung höchstens {e['worstCaseChf']:.4f}), ohne Quelle {e['noSource']}"
        )
    if not (args.fetch_only or args.dry_run):
        print(f"Kosten (geschätzt): CHF {result.spent:.4f}, Dateien: {len(result.files)}")
    for path in result.content:
        print(f"Inhalt: {path}")
    for path in result.kept:
        print(f"Mit Freigabe von Hand, nicht überschrieben: {path}")
    if result.stopped:
        cap = "content.max_chf" if args.content else "max_chf"
        print(f"Kostendeckel erreicht (vorlagen_probe.{cap}): offene Sätze ohne Text.")
    if result.error:
        raise SystemExit(f"Abbruch: {result.error}")


def run(args: argparse.Namespace) -> None:
    command = args.texts_command
    if command == "download":
        from .download import download

        councils = {"nr", "sr"} if args.council == "all" else {args.council}
        download(councils, args.session, legislature=args.legislature)
        return
    if command == "status":
        _status()
        return
    if command == "compare-result":
        _compare_result(args)
        return
    settings = load_text_settings()
    if command == "models":
        client = make_client(settings.endpoint(args.endpoint))
        try:
            for m in client.list_models():
                print(m)
        finally:
            client.close()
    elif command == "vertrag":
        changed = vertrag.write(settings)
        print(f"{vertrag.CONTRACT.name}: {'geändert' if changed else 'unverändert'}")
    elif command == "generate":
        _generate(args, settings)
    elif command == "check-ai":
        _check_ai(args, settings)
    elif command == "check":
        _check(args, settings)
    elif command == "ai-tidy":
        _ai_tidy(args, settings)
    elif command == "run":
        _run(args, settings)
    elif command == "dashboard":
        _dashboard(args, settings)
    elif command == "apply-draft":
        _apply_draft(args, settings)
    elif command == "topics":
        _topics(args, settings)
    elif command == "compare":
        _compare(args, settings)
    elif command == "messung":
        _messung(args, settings)
    elif command == "vorlagen-probe":
        _vorlagen_probe(args, settings)
