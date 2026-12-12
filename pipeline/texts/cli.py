"""Unterbefehl `monitor texts …`: KI-Texte erzeugen, prüfen und vergleichen.

Ohne Polars und DuckDB auch als `python -m pipeline.texts …` (Rechner ohne AVX2).
Anleitung: docs/texte-lokal.md
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import compare, store
from . import run as runner
from .budget import Budget
from .checks import apply_rule_checks
from .llm import make_client
from .settings import load_text_settings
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

    actions.add_parser("status", help="Übersicht über content/businesses/")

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
        default="produktion:mistral-small-4,eng:mistral-small-4",
        help="Einstellungen <produktion|eng>:<Modell> mit Komma",
    )
    mess.add_argument("--max-chf", type=float, default=3.0, help="Kostendeckel über alle")
    mess.add_argument("--per-language", type=int, default=2, help="Fehler pro Sprache")
    mess.add_argument("--out", type=Path, help="Ordner für Bericht und Einzelheiten")
    mess.add_argument("--summary", type=Path, help="Bericht zusätzlich in diese Datei")
    mess.add_argument("--dry-run", action="store_true", help="nur die eingebauten Fehler zeigen")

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


def _check(args, settings) -> None:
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
            counts["ohne Rohdaten (Zitate und Namen aus dem letzten Lauf)"] += 1
    print(dict(counts) or "Keine Dateien in content/businesses/")


def _run(args, settings) -> None:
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
    elif command == "generate":
        _generate(args, settings)
    elif command == "check-ai":
        _check_ai(args, settings)
    elif command == "check":
        _check(args, settings)
    elif command == "run":
        _run(args, settings)
    elif command == "topics":
        _topics(args, settings)
    elif command == "compare":
        _compare(args, settings)
    elif command == "messung":
        _messung(args, settings)
