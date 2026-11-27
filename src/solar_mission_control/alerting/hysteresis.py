"""Hysteresis filter preventing repeated threshold oscillation for alert incidents."""

from __future__ import annotations


class HysteresisFilter:
    """Requires risk to drop by ``margin`` below trigger threshold before auto-resolving."""

    def __init__(self, trigger_score: float = 20.0, margin: float = 5.0) -> None:
        self.trigger_score = float(trigger_score)
        self.margin = max(0.0, float(margin))

    def should_open(self, score: float) -> bool:
        return score >= self.trigger_score

    def should_stay_open(self, score: float) -> bool:
        return score >= max(0.0, self.trigger_score - self.margin)
