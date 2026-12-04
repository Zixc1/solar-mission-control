"""Storm-event contingency scores (POD, FAR, CSI, HSS) and storm vs quiet regime breakdowns."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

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


def _contiguous_episodes(flags: Sequence[bool]) -> List[tuple[int, int]]:
    episodes: List[tuple[int, int]] = []
    start: Optional[int] = None
    for idx, flag in enumerate(flags):
        if flag and start is None:
            start = idx
        elif not flag and start is not None:
            episodes.append((start, idx - 1))
            start = None
    if start is not None:
        episodes.append((start, len(flags) - 1))
    return episodes


def evaluate_storm_episodes(
    timestamps: Sequence[str],
    predicted: Sequence[float],
    observed: Sequence[float],
    *,
    threshold: float = -50.0,
    recovery_threshold: float = -30.0,
    onset_window_hours: int = 6,
) -> Dict[str, Any]:
    """Evaluate storm-episode detection, missed events, false alarms, onset timing, and recovery behavior."""
    n = min(len(timestamps), len(predicted), len(observed))
    if n == 0:
        return {
            "observed_episodes": 0,
            "detected_events": 0,
            "missed_events": 0,
            "false_alarm_episodes": 0,
            "mean_onset_timing_error_hours": None,
            "mean_abs_onset_timing_error_hours": None,
            "mean_peak_magnitude_error_nt": None,
            "recovery_n": 0,
            "recovery_mae_nt": None,
            "recovery_bias_nt": None,
            "episodes": [],
        }

    obs_flags = [float(o) <= threshold for o in observed[:n]]
    pred_flags = [float(p) <= threshold for p in predicted[:n]]
    obs_eps = _contiguous_episodes(obs_flags)
    pred_eps = _contiguous_episodes(pred_flags)

    matched_pred_eps = set()
    episode_rows: List[Dict[str, Any]] = []
    onset_errs: List[float] = []
    peak_mag_errs: List[float] = []
    rec_errs: List[float] = []

    for s_idx, e_idx in obs_eps:
        peak_idx = min(range(s_idx, e_idx + 1), key=lambda k: float(observed[k]))
        obs_peak_dst = float(observed[peak_idx])
        win_lo = max(0, s_idx - onset_window_hours)
        win_hi = min(n - 1, e_idx + onset_window_hours)

        pred_onset_idx: Optional[int] = None
        for p_idx, (ps, pe) in enumerate(pred_eps):
            if not (pe < win_lo or ps > win_hi):
                matched_pred_eps.add(p_idx)
                if pred_onset_idx is None:
                    pred_onset_idx = ps

        detected = pred_onset_idx is not None
        onset_err_h: Optional[float] = float(pred_onset_idx - s_idx) if pred_onset_idx is not None else None
        if onset_err_h is not None:
            onset_errs.append(onset_err_h)

        pred_win_peak = min(float(predicted[k]) for k in range(max(0, s_idx), min(n, e_idx + 3)))
        peak_mag_err = round(pred_win_peak - obs_peak_dst, 2)
        peak_mag_errs.append(peak_mag_err)

        # Post-peak recovery behavior until observed > recovery_threshold or next storm
        rec_end = peak_idx
        while rec_end + 1 < n and float(observed[rec_end + 1]) <= recovery_threshold and (rec_end + 1 == peak_idx or float(observed[rec_end + 1]) >= float(observed[rec_end]) - 15.0):
            rec_end += 1
        ep_rec_errs = [float(predicted[k]) - float(observed[k]) for k in range(peak_idx, rec_end + 1)]
        rec_errs.extend(ep_rec_errs)
        ep_rec_mae = round(sum(abs(x) for x in ep_rec_errs) / len(ep_rec_errs), 2) if ep_rec_errs else None
        ep_rec_bias = round(sum(ep_rec_errs) / len(ep_rec_errs), 2) if ep_rec_errs else None

        episode_rows.append({
            "observed_onset": timestamps[s_idx],
            "observed_peak_time": timestamps[peak_idx],
            "observed_peak_dst_nt": round(obs_peak_dst, 2),
            "detected": detected,
            "predicted_onset": timestamps[pred_onset_idx] if pred_onset_idx is not None else None,
            "onset_timing_error_hours": onset_err_h,
            "peak_magnitude_error_nt": peak_mag_err,
            "recovery_n": len(ep_rec_errs),
            "recovery_mae_nt": ep_rec_mae,
            "recovery_bias_nt": ep_rec_bias,
        })

    false_alarms = len(pred_eps) - len(matched_pred_eps)
    detected_cnt = sum(1 for ep in episode_rows if ep["detected"])
    return {
        "observed_episodes": len(obs_eps),
        "detected_events": detected_cnt,
        "missed_events": len(obs_eps) - detected_cnt,
        "false_alarm_episodes": false_alarms,
        "mean_onset_timing_error_hours": round(sum(onset_errs) / len(onset_errs), 2) if onset_errs else None,
        "mean_abs_onset_timing_error_hours": round(sum(abs(x) for x in onset_errs) / len(onset_errs), 2) if onset_errs else None,
        "mean_peak_magnitude_error_nt": round(sum(peak_mag_errs) / len(peak_mag_errs), 2) if peak_mag_errs else None,
        "recovery_n": len(rec_errs),
        "recovery_mae_nt": round(sum(abs(x) for x in rec_errs) / len(rec_errs), 2) if rec_errs else None,
        "recovery_bias_nt": round(sum(rec_errs) / len(rec_errs), 2) if rec_errs else None,
        "episodes": episode_rows,
    }
