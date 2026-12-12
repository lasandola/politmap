"""Blindvergleich der Modelle an einem Testset.

Jedes Modell schreibt die Texte zu denselben Geschäften. Eine HTML-Seite zeigt die
Varianten pro Geschäft in zufälliger Reihenfolge als A, B, C, ohne Modellnamen. Der
Schlüssel liegt in einer eigenen Datei und wird erst nach der Bewertung geöffnet
(`monitor texts compare-result`). Alles bleibt lokal unter data/texts/compare/.
"""

import html
import json
import random
import string
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from ..paths import DATA
from . import store
from .budget import Budget
from .checks import apply_rule_checks
from .generate import ai_check, generate_record, lms_load, model_info
from .llm import ModelError, make_client
from .settings import TEXT_KINDS, Model, TextSettings
from .source import BusinessSource

COMPARE = DATA / "texts" / "compare"
CRITERIA = {
    "korrekt": "Inhalt korrekt und vollständig genug",
    "neutral": "Neutral, nichts bewertet",
    "verstaendlich": "Einfache Sprache verständlich",
    "sprachen": "Französisch und Italienisch gut",
}
FEDERAL_COUNCIL = "GESCHAEFTDESBUNDESRA"


def sample_ids(sources: dict[int, BusinessSource], n: int, seed: int) -> list[int]:
    """Zufällige Auswahl, Bundesratsgeschäfte und Vorstösse im Verhältnis der Daten."""
    rng = random.Random(seed)
    groups = {
        True: sorted(i for i, s in sources.items() if s.type_key == FEDERAL_COUNCIL),
        False: sorted(i for i, s in sources.items() if s.type_key != FEDERAL_COUNCIL),
    }
    total = sum(len(g) for g in groups.values())
    if total <= n:
        return sorted(sources)
    picked = []
    share = len(groups[True]) / total
    k_brg = min(len(groups[True]), round(n * share))
    picked += rng.sample(groups[True], k_brg)
    picked += rng.sample(groups[False], min(len(groups[False]), n - k_brg))
    return sorted(picked)


@dataclass(frozen=True)
class Pair:
    """Modellpaar im Vergleich: schreibendes Modell und Prüfer einer anderen Familie."""

    writer: Model
    checker: Model | None

    @property
    def name(self) -> str:
        return f"{self.writer.key}+{self.checker.key}" if self.checker else self.writer.key


def pairs(settings: TextSettings, entries: list[str], default_checker: str | None) -> list[Pair]:
    """Paare aus «writer» oder «writer:checker». Der Prüfer muss aus einer anderen
    Modellfamilie stammen als das schreibende Modell; sonst bricht der Vergleich ab."""
    out = []
    for entry in entries:
        writer_key, _, checker_key = entry.partition(":")
        writer = settings.model(writer_key.strip())
        key = checker_key.strip() or default_checker
        checker = settings.model(key) if key else None
        if checker is not None and checker.family == writer.family:
            raise SystemExit(
                f"{writer.key} und Prüfer {checker.key} sind beide {writer.family}. Prüfer einer "
                f"anderen Familie angeben, z. B. --models {writer.key}:<prüfer> oder --checker."
            )
        out.append(Pair(writer, checker))
    names = [p.name for p in out]
    if len(set(names)) != len(names):
        raise SystemExit(f"Modellpaar doppelt: {names}")
    return out


def run_pairs(
    pairs_: list[Pair],
    chosen: dict[int, BusinessSource],
    settings: TextSettings,
    names,
    budget: Budget,
    run_dir: Path,
    no_lms: bool = False,
) -> dict[str, dict[int, dict]]:
    """Jedes Paar schreibt und prüft dieselben Geschäfte. LM Studio lädt nur lokale Modelle
    (Endpunkt lmstudio), API-Modelle laufen ohne. Kostendeckel wie bei `run`."""
    candidates: dict[str, dict[int, dict]] = {}
    for pair in pairs_:
        folder = run_dir / "candidates" / pair.name
        records: dict[int, dict] = {}
        candidates[pair.name] = records
        if budget.exhausted():
            print(f"  {pair.name}: Kostendeckel erreicht, übersprungen")
            continue
        if not no_lms:
            lms_load(pair.writer)
        client = make_client(pair.writer.endpoint)
        info = model_info(pair.writer)
        try:
            for i, src in enumerate(chosen.values(), start=1):
                if budget.exhausted():
                    print(f"  {pair.name}: Kostendeckel erreicht")
                    break
                record = generate_record(src, settings, pair.writer, client, names, info)
                budget.add(pair.writer, record["generated"]["usage"])
                store.write(record, folder)
                records[src.id] = record
                u = record["generated"]["usage"]
                print(f"  {pair.writer.key} [{i}/{len(chosen)}] {src.number}: {u['seconds']} s")
        finally:
            client.close()
        if pair.checker is None:
            continue
        if not no_lms:
            lms_load(pair.checker)
        client = make_client(pair.checker.endpoint)
        info = model_info(pair.checker)
        try:
            for bid, record in sorted(records.items()):
                untranslated = ((record.get("generated") or {}).get("translation") or {}).get(
                    "skipped"
                )
                if (
                    record.get("error")
                    or not record.get("texts")
                    or untranslated
                    or budget.exhausted()
                ):
                    continue
                try:
                    record = ai_check(chosen[bid], record, settings, pair.checker, client, info)
                except ModelError as e:
                    budget.add(pair.checker, e.usage.as_dict(pair.checker.price))
                    print(f"  {pair.checker.key} {chosen[bid].number}: keine Prüfung ({e})")
                    continue
                apply_rule_checks(record, settings, chosen[bid], names)
                budget.add(pair.checker, record["checks"]["ai"]["usage"])
                store.write(record, folder)
                records[bid] = record
        finally:
            client.close()
    return candidates


def new_run_dir(root: Path = COMPARE) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = root / stamp
    (path / "candidates").mkdir(parents=True, exist_ok=True)
    return path


def _render_texts(record: dict, languages: list[str]) -> str:
    if record.get("error") or not record.get("texts"):
        return '<p class="error">Keine Texte (Modell lieferte keine gültige Antwort).</p>'
    labels = {"teaser": "Worum es geht", "summary": "Zusammenfassung", "summaryEasy": "Einfach"}
    parts = []
    for lang in languages:
        rows = []
        for kind in TEXT_KINDS:
            sentences = record["texts"].get(lang, {}).get(kind, [])
            text = " ".join(s["text"] for s in sentences)
            rows.append(f"<dt>{labels[kind]}</dt><dd>{html.escape(text)}</dd>")
        is_open = " open" if lang == languages[0] else ""
        parts.append(
            f"<details{is_open}><summary>{lang}</summary><dl>{''.join(rows)}</dl></details>"
        )
    return "".join(parts)


def build_blind_page(
    run: str,
    sources: dict[int, BusinessSource],
    candidates: dict[str, dict[int, dict]],
    languages: list[str],
    seed: int,
) -> tuple[str, dict]:
    """HTML der Bewertungsseite und Schlüssel {Geschäft: {Buchstabe: Modell}}."""
    rng = random.Random(seed)
    models = sorted(candidates)
    key: dict[str, dict[str, str]] = {}
    sections = []
    for bid in sorted(sources):
        order = models[:]
        rng.shuffle(order)
        letters = dict(zip(string.ascii_uppercase, order, strict=False))
        key[str(bid)] = letters
        src = sources[bid]
        source_text = "\n\n".join(
            f"[{name}]\n{text}" for name, text in src.fields.get("de", {}).items() if text
        )
        variants = []
        for letter, model in letters.items():
            record = candidates[model].get(bid) or {}
            scores = "".join(
                f'<label>{html.escape(label)} <select data-b="{bid}" data-v="{letter}" '
                f'data-c="{c}"><option value="">–</option>'
                + "".join(f"<option>{i}</option>" for i in range(1, 6))
                + "</select></label>"
                for c, label in CRITERIA.items()
            )
            variants.append(
                f"<article><h3>Variante {letter}</h3>{_render_texts(record, languages)}"
                f'<div class="scores">{scores}</div></article>'
            )
        best = "".join(
            f'<label><input type="radio" name="best-{bid}" value="{letter}" data-b="{bid}" '
            f'data-best="1"> {letter}</label>'
            for letter in letters
        )
        sections.append(
            f'<section id="b{bid}"><h2>{html.escape(src.number or str(bid))} '
            f"{html.escape(src.title.get('de', ''))}</h2>"
            f'<p><a href="{html.escape(src.url)}" target="_blank" rel="noopener">'
            "Geschäft auf parlament.ch</a></p>"
            f"<details><summary>Amtliche Quelle (de)</summary><pre>"
            f"{html.escape(source_text)}</pre></details>"
            f'<div class="variants">{"".join(variants)}</div>'
            f'<p class="best">Beste Variante: {best}</p>'
            f'<textarea data-b="{bid}" data-comment="1" placeholder="Bemerkung"></textarea>'
            "</section>"
        )
    page = _PAGE.replace("{{RUN}}", html.escape(run)).replace("{{SECTIONS}}", "".join(sections))
    return page, key


def write_run(
    run_dir: Path,
    sources: dict[int, BusinessSource],
    candidates: dict[str, dict[int, dict]],
    languages: list[str],
    seed: int,
) -> tuple[Path, Path]:
    page, key = build_blind_page(run_dir.name, sources, candidates, languages, seed)
    page_path = run_dir / "blind.html"
    key_path = run_dir / "schluessel.json"
    page_path.write_text(page, encoding="utf-8")
    key_path.write_text(json.dumps(key, indent=1), encoding="utf-8")
    (run_dir / "auswahl.json").write_text(
        json.dumps({"seed": seed, "ids": sorted(sources), "models": sorted(candidates)}),
        encoding="utf-8",
    )
    return page_path, key_path


def load_candidates(run_dir: Path) -> dict[str, dict[int, dict]]:
    out: dict[str, dict[int, dict]] = {}
    for folder in sorted((run_dir / "candidates").iterdir()):
        if folder.is_dir():
            out[folder.name] = {r["id"]: r for _, r in store.all_records(folder)}
    return out


def _fails_rules(record: dict) -> bool:
    """Mindestens ein fail-Befund der Regeln (ohne Befunde der KI-Prüfung und ohne
    «KI-Prüfung fehlt»; die stehen in eigenen Spalten)."""
    if record.get("error"):
        return True
    return any(
        x.get("level") == "fail" and not x["check"].startswith("ai_")
        for x in (record.get("checks") or {}).get("rules") or []
    )


def _ai_findings(record: dict) -> bool:
    return bool(((record.get("checks") or {}).get("ai") or {}).get("findings"))


def _chf(record: dict) -> float:
    gen = ((record.get("generated") or {}).get("usage") or {}).get("chf") or 0.0
    ai = (((record.get("checks") or {}).get("ai") or {}).get("usage") or {}).get("chf") or 0.0
    return float(gen) + float(ai)


def summarize(run_dir: Path, ratings: dict) -> str:
    """Löst den Schlüssel auf und fasst die Bewertungen pro Modell zusammen (Markdown)."""
    key = json.loads((run_dir / "schluessel.json").read_text(encoding="utf-8"))
    candidates = load_candidates(run_dir)
    scores: dict[str, dict[str, list[int]]] = {m: {c: [] for c in CRITERIA} for m in candidates}
    best: dict[str, int] = dict.fromkeys(candidates, 0)
    for bid, per_business in (ratings.get("ratings") or {}).items():
        letters = key.get(bid, {})
        for letter, values in (per_business.get("variants") or {}).items():
            model = letters.get(letter)
            if not model:
                continue
            for c in CRITERIA:
                if str(values.get(c, "")).isdigit():
                    scores[model][c].append(int(values[c]))
        if (model := letters.get(per_business.get("best", ""))) is not None:
            best[model] += 1

    lines = [
        f"# Blindvergleich {run_dir.name}",
        "",
        "| Modell | "
        + " | ".join(CRITERIA)
        + " | beste | Prüfung fail | korrigiert | KI-Befunde | Tokens aus | Sekunden | CHF |",
        "| --- | "
        + " | ".join("---" for _ in CRITERIA)
        + " | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for model in sorted(candidates):
        records = list(candidates[model].values())
        fails = sum(1 for r in records if _fails_rules(r))
        corrected = sum(1 for r in records if (r.get("generated") or {}).get("correction"))
        usage = [(r.get("generated") or {}).get("usage") or {} for r in records]
        out_tokens = sum(u.get("outputTokens", 0) for u in usage)
        seconds = sum(u.get("seconds", 0) for u in usage)
        checked = [r for r in records if (r.get("checks") or {}).get("ai")]
        ai = f"{sum(1 for r in checked if _ai_findings(r))}/{len(checked)}" if checked else "–"
        chf = sum(_chf(r) for r in sorted(records, key=lambda r: r["id"]))
        cells = [f"{mean(scores[model][c]):.2f}" if scores[model][c] else "–" for c in CRITERIA]
        lines.append(
            f"| {model} | "
            + " | ".join(cells)
            + f" | {best[model]} | {fails}/{len(records)} | {corrected}/{len(records)} | {ai}"
            + f" | {out_tokens} | {seconds:.0f}"
            + f" | {chf:.4f} |"
        )
    lines += [
        "",
        "Skala 1 (schlecht) bis 5 (sehr gut). «Prüfung fail»: Geschäfte mit mindestens einem "
        "Befund der Stufe fail in den regelbasierten Prüfungen (nach der Korrekturrunde). "
        "«korrigiert»: Geschäfte mit Korrekturrunde. «KI-Befunde»: geprüfte "
        "Geschäfte mit mindestens einem Befund der KI-Prüfung. CHF: geschätzte Kosten "
        "(Schreiben und Prüfen).",
    ]
    return "\n".join(lines) + "\n"


_PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blindvergleich {{RUN}}</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;
  color:#1d1d1b}
header{position:sticky;top:0;background:#fff;padding:.5rem 0;border-bottom:1px solid #ccc;
  z-index:1}
section{border-top:2px solid #1d1d1b;margin-top:2.5rem;padding-top:1rem}
.variants{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1rem}
article{border:1px solid #ccc;border-radius:6px;padding:.75rem}
dt{font-weight:600;margin-top:.5rem}dd{margin:0}
pre{white-space:pre-wrap;background:#f6f5f2;padding:.75rem;font-size:14px}
.scores label{display:block;font-size:14px;margin-top:.25rem}
textarea{width:100%;min-height:3rem;margin-top:.5rem}
.error{color:#a00}
</style></head><body>
<header><strong>Blindvergleich {{RUN}}</strong> · Bewertungen werden im Browser gespeichert.
<button id="export">Bewertungen herunterladen</button> <span id="count"></span></header>
<p>Bitte jede Variante von 1 (schlecht) bis 5 (sehr gut) bewerten und pro Geschäft die beste
wählen. Die Reihenfolge ist zufällig, die Modelle sind nicht genannt. Den Schlüssel
(schluessel.json) erst nach dem Herunterladen der Bewertungen öffnen.</p>
{{SECTIONS}}
<script>
const RUN = "{{RUN}}";
const store = JSON.parse(localStorage.getItem("blind-" + RUN) || '{"ratings":{}}');
store.run = RUN;
const save = () => {
  localStorage.setItem("blind-" + RUN, JSON.stringify(store));
  const done = Object.values(store.ratings).filter((r) => r.best).length;
  document.getElementById("count").textContent = done + " Geschäfte mit bester Variante";
};
const empty = { variants: {}, best: "", comment: "" };
const get = (b) => store.ratings[b] ?? empty;
const entry = (b) => (store.ratings[b] ??= { variants: {}, best: "", comment: "" });
document.querySelectorAll("select[data-b]").forEach((el) => {
  const v = get(el.dataset.b).variants[el.dataset.v] ?? {};
  el.value = v[el.dataset.c] ?? "";
  el.addEventListener("change", () => {
    const e = entry(el.dataset.b);
    (e.variants[el.dataset.v] ??= {})[el.dataset.c] = el.value;
    save();
  });
});
document.querySelectorAll("input[data-best]").forEach((el) => {
  el.checked = get(el.dataset.b).best === el.value;
  el.addEventListener("change", () => { entry(el.dataset.b).best = el.value; save(); });
});
document.querySelectorAll("textarea[data-comment]").forEach((el) => {
  el.value = get(el.dataset.b).comment;
  el.addEventListener("input", () => { entry(el.dataset.b).comment = el.value; save(); });
});
document.getElementById("export").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(store, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "bewertungen-" + RUN + ".json";
  a.click();
});
save();
</script></body></html>
"""
