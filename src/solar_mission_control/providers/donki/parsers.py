"""Parsers for NASA DONKI space weather event feeds."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.solar_events import (
    CME,
    DonkiNotification,
    GeomagneticStorm,
    HighSpeedStream,
    InterplanetaryShock,
    MagnetopauseCrossing,
    RadiationBeltEnhancement,
    SolarEnergeticParticle,
    SolarFlare,
    WSAEnlilSimulation,
)
from solar_mission_control.processing.finite_numbers import as_bool, as_int, as_optional_float
from solar_mission_control.processing.timestamps import parse_utc_timestamp


def parse_flares(rows: List[Dict[str, Any]]) -> List[SolarFlare]:
    out: List[SolarFlare] = []
    for row in rows:
        out.append(
            SolarFlare(
                flare_id=str(row.get("flrID") or row.get("activityID") or ""),
                begin_time=parse_utc_timestamp(row.get("beginTime")),
                peak_time=parse_utc_timestamp(row.get("peakTime")),
                end_time=parse_utc_timestamp(row.get("endTime")),
                class_type=str(row.get("classType") or ""),
                source_location=str(row.get("sourceLocation") or ""),
                active_region=as_int(row.get("activeRegionNum")),
                note=str(row.get("note") or ""),
            )
        )
    return out


def parse_cmes(rows: List[Dict[str, Any]]) -> List[CME]:
    """Parse DONKI CME entries filtering non-dict analyses and parsing booleans strictly."""
    out: List[CME] = []
    for row in rows:
        raw_analyses = row.get("cmeAnalyses")
        analyses = [a for a in raw_analyses if isinstance(a, dict)] if isinstance(raw_analyses, list) else []
        chosen: Dict[str, Any] = {}
        for a in analyses:
            if as_bool(a.get("isMostAccurate"), False):
                chosen = a
                break
        if not chosen and analyses:
            chosen = analyses[0]

        enlil_list = chosen.get("enlilList")
        enlil_dicts = [e for e in enlil_list if isinstance(e, dict)] if isinstance(enlil_list, list) else []
        est_arrival = None
        for e in enlil_dicts:
            arr = parse_utc_timestamp(e.get("estimatedShockArrivalTime"))
            if arr is not None:
                est_arrival = arr
                break
        earth_gb = any(as_bool(e.get("isEarthGB"), False) for e in enlil_dicts)
        lon = as_optional_float(chosen.get("longitude"))
        lon_earth = lon is not None and -45.0 <= lon <= 45.0

        out.append(
            CME(
                activity_id=str(row.get("activityID") or ""),
                start_time=parse_utc_timestamp(row.get("startTime")),
                speed_kms=as_optional_float(chosen.get("speed")),
                half_angle_deg=as_optional_float(chosen.get("halfAngle")),
                latitude_deg=as_optional_float(chosen.get("latitude")),
                longitude_deg=lon,
                cme_type=str(chosen.get("type") or ""),
                is_earth_directed=(est_arrival is not None) or earth_gb or as_bool(chosen.get("isEarthGB"), False) or lon_earth,
                is_most_accurate=as_bool(chosen.get("isMostAccurate"), False),
                note=str(row.get("note") or ""),
                estimated_arrival=est_arrival,
            )
        )
    return out


def parse_cme_analyses(rows: List[Dict[str, Any]]) -> List[CME]:
    """Parse standalone DONKI CMEAnalysis records."""
    out: List[CME] = []
    for row in rows:
        out.append(
            CME(
                activity_id=str(row.get("associatedCMEID") or row.get("activityID") or ""),
                start_time=parse_utc_timestamp(row.get("time21_5") or row.get("startTime")),
                speed_kms=as_optional_float(row.get("speed")),
                half_angle_deg=as_optional_float(row.get("halfAngle")),
                latitude_deg=as_optional_float(row.get("latitude")),
                longitude_deg=as_optional_float(row.get("longitude")),
                cme_type=str(row.get("type") or ""),
                is_earth_directed=as_bool(row.get("isEarthGB"), False),
                is_most_accurate=as_bool(row.get("isMostAccurate"), False),
                note=str(row.get("note") or ""),
            )
        )
    return out


def parse_geomagnetic_storms(rows: List[Dict[str, Any]]) -> List[GeomagneticStorm]:
    out: List[GeomagneticStorm] = []
    for row in rows:
        raw_kp = row.get("allKpIndex")
        readings = [k for k in raw_kp if isinstance(k, dict)] if isinstance(raw_kp, list) else []
        vals = [v for v in (as_optional_float(k.get("kpIndex")) for k in readings) if v is not None]
        out.append(
            GeomagneticStorm(
                gst_id=str(row.get("gstID") or ""),
                start_time=parse_utc_timestamp(row.get("startTime")),
                max_kp=max(vals) if vals else None,
                kp_readings=readings,
            )
        )
    return out


def parse_shocks(rows: List[Dict[str, Any]]) -> List[InterplanetaryShock]:
    out: List[InterplanetaryShock] = []
    for row in rows:
        insts = row.get("instruments")
        names = [str(i.get("displayName", "")) for i in insts if isinstance(i, dict)] if isinstance(insts, list) else []
        out.append(
            InterplanetaryShock(
                activity_id=str(row.get("activityID") or ""),
                event_time=parse_utc_timestamp(row.get("eventTime")),
                location=str(row.get("location") or "Earth"),
                instruments=names,
            )
        )
    return out


def parse_seps(rows: List[Dict[str, Any]]) -> List[SolarEnergeticParticle]:
    out: List[SolarEnergeticParticle] = []
    for row in rows:
        insts = row.get("instruments")
        names = [str(i.get("displayName", "")) for i in insts if isinstance(i, dict)] if isinstance(insts, list) else []
        out.append(
            SolarEnergeticParticle(
                sep_id=str(row.get("sepID") or ""),
                event_time=parse_utc_timestamp(row.get("eventTime")),
                instruments=names,
            )
        )
    return out


def parse_hss(rows: List[Dict[str, Any]]) -> List[HighSpeedStream]:
    out: List[HighSpeedStream] = []
    for row in rows:
        insts = row.get("instruments")
        names = [str(i.get("displayName", "")) for i in insts if isinstance(i, dict)] if isinstance(insts, list) else []
        out.append(
            HighSpeedStream(
                hss_id=str(row.get("hssID") or ""),
                event_time=parse_utc_timestamp(row.get("eventTime")),
                instruments=names,
            )
        )
    return out


def parse_enlil(rows: List[Dict[str, Any]]) -> List[WSAEnlilSimulation]:
    out: List[WSAEnlilSimulation] = []
    for row in rows:
        out.append(
            WSAEnlilSimulation(
                simulation_id=str(row.get("simulationID") or ""),
                model_completion_time=parse_utc_timestamp(row.get("modelCompletionTime")),
                estimated_shock_arrival_time=parse_utc_timestamp(row.get("estimatedShockArrivalTime")),
                estimated_duration_hours=as_optional_float(row.get("estimatedDuration")),
                kp_18=as_optional_float(row.get("kp_18")),
                kp_90=as_optional_float(row.get("kp_90")),
                kp_135=as_optional_float(row.get("kp_135")),
                kp_180=as_optional_float(row.get("kp_180")),
                is_earth_gb=as_bool(row.get("isEarthGB"), False),
            )
        )
    return out


def parse_notifications(rows: List[Dict[str, Any]]) -> List[DonkiNotification]:
    out: List[DonkiNotification] = []
    for row in rows:
        out.append(
            DonkiNotification(
                message_id=str(row.get("messageID") or ""),
                message_type=str(row.get("messageType") or ""),
                issue_time=parse_utc_timestamp(row.get("messageIssueTime")),
                body=str(row.get("messageBody") or ""),
            )
        )
    return out


def _linked_ids(row: Dict[str, Any]) -> List[str]:
    linked = row.get("linkedEvents")
    if not isinstance(linked, list):
        return []
    out: List[str] = []
    for item in linked:
        if isinstance(item, dict) and item.get("activityID"):
            out.append(str(item["activityID"]))
    return out


def parse_mpc(rows: List[Dict[str, Any]]) -> List[MagnetopauseCrossing]:
    out: List[MagnetopauseCrossing] = []
    for row in rows:
        insts = row.get("instruments")
        names = [str(i.get("displayName", "")) for i in insts if isinstance(i, dict)] if isinstance(insts, list) else []
        out.append(
            MagnetopauseCrossing(
                mpc_id=str(row.get("mpcID") or row.get("activityID") or ""),
                event_time=parse_utc_timestamp(row.get("eventTime")),
                instruments=names,
                linked_event_ids=_linked_ids(row),
            )
        )
    return out


def parse_rbe(rows: List[Dict[str, Any]]) -> List[RadiationBeltEnhancement]:
    out: List[RadiationBeltEnhancement] = []
    for row in rows:
        insts = row.get("instruments")
        names = [str(i.get("displayName", "")) for i in insts if isinstance(i, dict)] if isinstance(insts, list) else []
        out.append(
            RadiationBeltEnhancement(
                rbe_id=str(row.get("rbeID") or row.get("activityID") or ""),
                event_time=parse_utc_timestamp(row.get("eventTime")),
                instruments=names,
                linked_event_ids=_linked_ids(row),
            )
        )
    return out
