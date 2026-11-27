"""Storm-event contingency scores (POD, FAR, CSI, HSS) and storm vs quiet regime breakdowns."""

from __future__ import annotations

from typing import Dict, Optional, Sequence

from solar_mission_control.verification.metrics import compute_continuous_metrics


def compute_event_contingency(
    predicted: Sequence[float],
    observed: Sequence[float],
    *,
    threshold: float = -50.0,
    less_than: bool = True,
) -> Dict[str, Optional[float]]:
    """Compute binary storm-event scores (hits, misses, false alarms, POD, FAR, CSI, HSS)."""
    n = min(len(predicted), len(observed))
    if n == 0:
        return {"n": 0, "hits": 0, "misses": 0, "false_alarms": 0, "correct_negatives": 0, "pod": None, "far": None, "csi": None, "hss": None}

    hits = misses = false_alarms = correct_neg = 0
    for p, o in zip(predicted[:n], observed[:n]):
        p_ev = (p <= threshold) if less_than else (p >= threshold)
        o_ev = (o <= threshold) if less_than else (o >= threshold)
        if p_ev and o_ev:
            hits += 1
        elif o_ev and not p_ev:
            misses += 1
        elif p_ev and not o_ev:
            false_alarms += 1
        else:
            correct_neg += 1

    pod = round(hits / (hits + misses), 4) if (hits + misses) > 0 else None
    far = round(false_alarms / (hits + false_alarms), 4) if (hits + false_alarms) > 0 else None
    csi = round(hits / (hits + misses + false_alarms), 4) if (hits + misses + false_alarms) > 0 else None

    denom = (hits + misses) * (misses + correct_neg) + (hits + false_alarms) * (false_alarms + correct_neg)
    hss = round(2.0 * (hits * correct_neg - misses * false_alarms) / denom, 4) if denom > 0 else None

    return {
        "n": n,
        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "correct_negatives": correct_neg,
        "pod": pod,
        "far": far,
        "csi": csi,
        "hss": hss,
    }


def storm_quiet_breakdown(
    predicted: Sequence[float],
    observed: Sequence[float],
    persistence: Optional[Sequence[float]] = None,
    *,
    storm_threshold: float = -50.0,
    less_than: bool = True,
) -> Dict[str, Dict[str, Optional[float]]]:
    """Report separate verification metrics for storm vs quiet periods."""
    storm_p, storm_o, storm_pers = [], [], []
    quiet_p, quiet_o, quiet_pers = [], [], []
    for i, (p, o) in enumerate(zip(predicted, observed)):
        is_storm = (o <= storm_threshold) if less_than else (o >= storm_threshold)
        pers_v = persistence[i] if (persistence is not None and i < len(persistence)) else None
        if is_storm:
            storm_p.append(p)
            storm_o.append(o)
            if pers_v is not None:
                storm_pers.append(pers_v)
        else:
            quiet_p.append(p)
            quiet_o.append(o)
            if pers_v is not None:
                quiet_pers.append(pers_v)
    return {
        "storm": compute_continuous_metrics(storm_p, storm_o, storm_pers if len(storm_pers) == len(storm_p) else None),
        "quiet": compute_continuous_metrics(quiet_p, quiet_o, quiet_pers if len(quiet_pers) == len(quiet_p) else None),
    }
