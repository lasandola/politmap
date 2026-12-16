"""Kostendeckel, Zeitdeckel und Kostenübersicht eines Laufs.

Die Kosten sind geschätzt: Tokens aus der Antwort des Servers mal Preis aus
config/texts.yaml (models.<key>.price_chf_per_mtok). Gescheiterte Versuche zählen mit;
nennt der Server dazu keine Tokens, gilt eine konservative Schätzung (llm.estimate_usage).

Der Lauf prüft den Deckel vor jedem Geschäft und hält dabei eine Reserve für das nächste
Geschäft frei: das Mittel der bisherigen Geschäfte im Lauf, mindestens
budget.min_reserve_share × Deckel. Ein angefangenes Geschäft wird fertig. Was fertig ist,
bleibt gespeichert; welche Schritte der nächste Lauf wiederholt, steht in docs/texte.md.

Zeitdeckel (nur mit Frist, `run --deadline`, im Workflow jetzt + budget.max_minutes_per_run):
Ein neues Geschäft beginnt nur, wenn jetzt + Reserve vor der Frist liegt. Reserve = Mittel
der Dauer der bisherigen Geschäfte im Aufruf, vor dem ersten Geschäft 0 (siehe time_reserve).
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .settings import Model

# Grund, warum der Lauf stoppt (Budget.reason), und Name in Meldung und Zusammenfassung.
STOP_LABELS = {"cost": "Kostendeckel", "time": "Zeitdeckel"}


@dataclass
class ModelCost:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    chf: float = 0.0
    estimated_calls: int = 0


@dataclass
class Budget:
    max_chf: float | None = None
    min_reserve_share: float = 0.0
    per_model: dict[str, ModelCost] = field(default_factory=dict)
    reached: bool = False
    item_costs: list[float] = field(default_factory=list)  # Kosten je Geschäft im Lauf
    deadline: float | None = None  # Frist des Laufs in Unix-Sekunden, None = ohne Zeitdeckel
    clock: Callable[[], float] | None = None  # Uhr in Unix-Sekunden, None = time.time
    reason: str | None = None  # "cost" oder "time", sobald reached
    item_seconds: list[float] = field(default_factory=list)  # Dauer je Geschäft im Lauf
    _started_at: float | None = None

    @property
    def spent(self) -> float:
        return sum(c.chf for _, c in sorted(self.per_model.items()))

    def add(self, model: Model, usage: dict | None) -> None:
        """Verbrauch eines Datensatzes (generated.usage oder checks.ai.usage)."""
        u = usage or {}
        c = self.per_model.setdefault(model.key, ModelCost())
        c.calls += int(u.get("calls") or 0)
        c.input_tokens += int(u.get("inputTokens") or 0)
        c.output_tokens += int(u.get("outputTokens") or 0)
        c.estimated_calls += int(u.get("estimatedCalls") or 0)
        c.chf += model.cost_chf(int(u.get("inputTokens") or 0), int(u.get("outputTokens") or 0))

    @property
    def estimated_calls(self) -> int:
        return sum(c.estimated_calls for c in self.per_model.values())

    def now(self) -> float:
        return self.clock() if self.clock is not None else time.time()

    @property
    def stop_label(self) -> str:
        """«Kostendeckel» oder «Zeitdeckel», je nach Grund des Stopps (ohne Stopp: Kosten)."""
        return STOP_LABELS[self.reason or "cost"]

    def start(self) -> float:
        """Beginn eines Geschäfts: Stand der Kosten, für finish(). Merkt sich die Startzeit."""
        self._started_at = self.now()
        return self.spent

    def finish(self, start: float) -> None:
        """Ende eines Geschäfts: Kosten gehen ins Mittel der Reserve (nur Geschäfte mit
        Kosten), die Dauer ins Mittel der Zeitreserve (jedes Geschäft)."""
        cost = self.spent - start
        if cost > 0:
            self.item_costs.append(cost)
        if self._started_at is not None:
            self.item_seconds.append(max(0.0, self.now() - self._started_at))
            self._started_at = None

    def reserve(self) -> float:
        """Reserve für das nächste Geschäft in CHF."""
        if self.max_chf is None:
            return 0.0
        floor = self.min_reserve_share * self.max_chf
        if not self.item_costs:
            return floor
        mean = sum(sorted(self.item_costs)) / len(self.item_costs)
        return max(floor, mean)

    def time_reserve(self) -> float:
        """Zeitreserve für das nächste Geschäft in Sekunden: Mittel der bisherigen Geschäfte.

        Vor dem ersten Geschäft 0: Ohne Messung im Lauf wäre jeder feste Wert geraten, und
        die Dauer schwankt mit der Last beim Server stark. Das erste Geschäft beginnt also,
        solange die Frist nicht vorbei ist; für dieses eine Geschäft (und das Überziehen des
        letzten) hält der Workflow Abstand zwischen Frist und Zeitlimit des Jobs."""
        if not self.item_seconds:
            return 0.0
        return sum(sorted(self.item_seconds)) / len(self.item_seconds)

    def remaining_seconds(self) -> float | None:
        """Sekunden bis zur Frist (negativ: vorbei), None ohne Frist."""
        return None if self.deadline is None else self.deadline - self.now()

    def exhausted(self) -> bool:
        """Reicht der Deckel (Kosten oder Zeit) nicht mehr für ein weiteres Geschäft? Einmal
        erreicht, bleibt der Lauf gestoppt. Reichen beide nicht, gilt der Kostendeckel."""
        if self.reached:
            return True
        if self.max_chf is not None and self.spent + self.reserve() >= self.max_chf:
            self.reached, self.reason = True, "cost"
        elif self.deadline is not None and self.now() + self.time_reserve() >= self.deadline:
            self.reached, self.reason = True, "time"
        return self.reached
