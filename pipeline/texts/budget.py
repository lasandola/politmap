"""Kostendeckel und Kostenübersicht eines Laufs.

Die Kosten sind geschätzt: Tokens aus der Antwort des Servers mal Preis aus
config/texts.yaml (models.<key>.price_chf_per_mtok). Gescheiterte Versuche zählen mit;
nennt der Server dazu keine Tokens, gilt eine konservative Schätzung (llm.estimate_usage).

Der Lauf prüft den Deckel vor jedem Geschäft und hält dabei eine Reserve für das nächste
Geschäft frei: das Mittel der bisherigen Geschäfte im Lauf, mindestens
budget.min_reserve_share × Deckel. Ein angefangenes Geschäft wird fertig. Was fertig ist,
bleibt gespeichert; welche Schritte der nächste Lauf wiederholt, steht in docs/texte.md.
"""

from dataclasses import dataclass, field

from .settings import Model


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

    def start(self) -> float:
        """Beginn eines Geschäfts: Stand der Kosten, für finish()."""
        return self.spent

    def finish(self, start: float) -> None:
        """Ende eines Geschäfts: Kosten gehen ins Mittel der Reserve (nur Geschäfte mit Kosten)."""
        cost = self.spent - start
        if cost > 0:
            self.item_costs.append(cost)

    def reserve(self) -> float:
        """Reserve für das nächste Geschäft in CHF."""
        if self.max_chf is None:
            return 0.0
        floor = self.min_reserve_share * self.max_chf
        if not self.item_costs:
            return floor
        mean = sum(sorted(self.item_costs)) / len(self.item_costs)
        return max(floor, mean)

    def exhausted(self) -> bool:
        """Reicht der Deckel nicht mehr für ein weiteres Geschäft? Einmal erreicht, bleibt
        der Lauf gestoppt."""
        if self.max_chf is not None and self.spent + self.reserve() >= self.max_chf:
            self.reached = True
        return self.reached
