"""Real-member ensemble combiner with explicitly diagnostic member-disagreement spread."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np

from solar_mission_control.core.constants import ENSEMBLE_SPREAD_INTERPRETATION


@dataclass(frozen=True)
class EnsembleCombination:
    mean_nt: float
    std_nt: float
    mean_minus_std_nt: float
    mean_plus_std_nt: float
    member_predictions_nt: Dict[str, float]
    spread_interpretation: str = ENSEMBLE_SPREAD_INTERPRETATION


def combine_real_members(member_predictions_nt: Dict[str, float]) -> EnsembleCombination:
    """Combine genuine independent model members (never synthetic noise perturbations).

    Spread is explicitly labeled ``member_disagreement_diagnostic_only``, not a calibrated CI.
    """
    vals = np.asarray(list(member_predictions_nt.values()), dtype=float)
    mean_v = float(np.mean(vals))
    std_v = float(np.std(vals, ddof=0)) if len(vals) > 1 else 0.0
    return EnsembleCombination(
        mean_nt=round(mean_v, 2),
        std_nt=round(std_v, 2),
        mean_minus_std_nt=round(mean_v - std_v, 2),
        mean_plus_std_nt=round(mean_v + std_v, 2),
        member_predictions_nt={k: round(float(v), 2) for k, v in member_predictions_nt.items()},
        spread_interpretation=ENSEMBLE_SPREAD_INTERPRETATION,
    )
