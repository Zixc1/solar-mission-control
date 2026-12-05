"""Stdlib-only unit tests for extended SunPy providers (HEK, JSOC, SOAR, CDAWeb, SHARP, Cutout)."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.providers.lyra import filter_lyra_rows_with_lytaf
from solar_mission_control.providers.sunpy import (
    SUVI_SWPC_QUICKLOOK_URLS,
    acquire_hmi_reprojection_plates,
    compute_goes_xrs_temperature_em,
    find_latest_hmi_magnetogram_fits,
    imagery as imagery_mod,
    parse_noaa_heliographic_location,
    summarize_goes_temp_em_rows,
    summarize_solo_mag_dataframe,
)
from solar_mission_control.providers.sunpy.cutout import pick_target_active_region
from solar_mission_control.providers.sunpy.hek import _extract_hek_rows
from solar_mission_control.providers.sunpy.sharp import _select_best_sharp_record
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine


class TestSunpyExtended(unittest.TestCase):
    def test_hek_row_extraction_is_json_safe(self) -> None:
        class _Masked:
            masked = True

        class _Scalar:
            def item(self) -> float:
                return 1450.5

        class _FakeHekTable(list):
            colnames = ["event_type", "fl_goescls", "fl_peakflux", "ar_noaanum", "SOL_standard"]

            def show(self, *cols):  # type: ignore[no-untyped-def]
                return self

        tbl = _FakeHekTable([
            {
                "event_type": "FL",
                "fl_goescls": "M1.4",
                "fl_peakflux": _Scalar(),
                "ar_noaanum": _Masked(),
                "SOL_standard": "SOL2026-11-29T10:00:00",
            }
        ])
        rows = _extract_hek_rows({"hek": tbl})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fl_goescls"], "M1.4")
        self.assertEqual(rows[0]["fl_peakflux"], 1450.5)
        self.assertIsNone(rows[0]["ar_noaanum"])
        json.dumps(rows)

    def test_jsoc_quality_keyword_and_metadata_extraction(self) -> None:
        class _FakeBlock(list):
            colnames = ["T_REC", "CAR_ROT", "QUALITY"]

            def show(self):  # type: ignore[no-untyped-def]
                return self

        res = SimpleNamespace(
            file_num=1,
            __getitem__=lambda self, k: _FakeBlock([{"T_REC": "2026.11.29_14:00:00_TAI", "CAR_ROT": 2317, "QUALITY": 0}]),
        )
        # Verify _extract_jsoc_metadata handles dict-like unified response
        unified = {"jsoc": _FakeBlock([{"T_REC": "2026.11.29_14:00:00_TAI", "CAR_ROT": 2317, "QUALITY": 0}])}
        meta = imagery_mod._extract_jsoc_metadata(unified)
        self.assertEqual(meta["car_rot"], 2317)
        self.assertEqual(meta["quality"], 0)

        calls: list[tuple] = []

        class _FakeFido:
            @staticmethod
            def search(*args):  # type: ignore[no-untyped-def]
                calls.append(args)
                return SimpleNamespace(file_num=1)

        class _FakeKeyword:
            def __init__(self, kw: str) -> None:
                self.kw = kw

            def __eq__(self, val: object) -> tuple:  # type: ignore[override]
                return ("Keyword", self.kw, val)

        fake_u = SimpleNamespace(hour=timedelta(hours=1), minute=timedelta(minutes=1), second=timedelta(seconds=1))
        fake_a = SimpleNamespace(
            Time=lambda s, e: ("Time", s, e),
            Sample=lambda val: ("Sample", val),
            jsoc=SimpleNamespace(
                Series=lambda s: ("Series", s),
                Segment=lambda seg: ("Segment", seg),
                Notify=lambda em: ("Notify", em),
                Keyword=_FakeKeyword,
            ),
        )
        selected = imagery_mod._search_jsoc_single_latest(
            _FakeFido,
            fake_a,
            fake_u,
            lambda d: d,
            series="hmi.M_45s_nrt",
            segment="magnetogram",
            hours=6,
            sample_min=45,
            end=datetime(2026, 11, 29, 14, 0, tzinfo=timezone.utc),
            jsoc_email="ops@example.org",
            quality_zero=True,
        )
        self.assertIsNotNone(selected)
        self.assertIn(("Keyword", "QUALITY", 0), calls[0])

    def test_solo_eui_catalog_entries_present(self) -> None:
        keys = {e["key"]: e for e in imagery_mod._IMAGERY_CATALOG}
        self.assertIn("solo_eui_fsi174", keys)
        self.assertIn("solo_eui_fsi304", keys)
        self.assertEqual(keys["solo_eui_fsi174"]["category"], "solo")
        self.assertEqual(keys["solo_eui_fsi304"]["sunpy_kind"], "solo_eui")

    def test_cdaweb_solo_mag_summary(self) -> None:
        rows = [
            {"timestamp": "2026-11-28T00:00:00Z", "B_RTN_0": 3.0, "B_RTN_1": 4.0, "B_RTN_2": 0.0},
            {"timestamp": "2026-11-28T00:01:00Z", "B_RTN_0": float("nan"), "B_RTN_1": 1.0, "B_RTN_2": 1.0},
            {"timestamp": "2026-11-28T00:02:00Z", "B_RTN_0": 0.0, "B_RTN_1": 0.0, "B_RTN_2": 10.0},
        ]
        summary = summarize_solo_mag_dataframe(rows)
        self.assertTrue(summary["available"])
        self.assertEqual(summary["sample_count"], 2)
        self.assertEqual(summary["median_bt_nt"], 7.5)
        self.assertEqual(summary["max_bt_nt"], 10.0)
        self.assertEqual(summary["end_utc"], "2026-11-28T00:02:00Z")

    def test_sharp_record_selection_prefers_high_risk_noaa_ar(self) -> None:
        class _FakeBlock(list):
            colnames = ["T_REC", "HARPNUM", "NOAA_ARS", "USFLUX", "CAR_ROT"]

            def show(self):  # type: ignore[no-untyped-def]
                return self

        res = {
            "jsoc": _FakeBlock([
                {"T_REC": "2026.11.29_12:00:00_TAI", "HARPNUM": 1001, "NOAA_ARS": "14500", "USFLUX": 1e22, "CAR_ROT": 2317},
                {"T_REC": "2026.11.29_12:00:00_TAI", "HARPNUM": 1002, "NOAA_ARS": "14584", "USFLUX": 5e21, "CAR_ROT": 2317},
            ])
        }
        ars = [
            {"region": "14500", "m_flare_prob": 5, "x_flare_prob": 0, "area": 100},
            {"region": "14584", "m_flare_prob": 45, "x_flare_prob": 10, "area": 300},
        ]
        chosen = _select_best_sharp_record(res, ars)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["harpnum"], 1002)
        self.assertEqual(chosen["noaa_ars"], "14584")

    def test_cutout_noaa_location_parser_and_target_picker(self) -> None:
        self.assertEqual(parse_noaa_heliographic_location("S12E34"), (-12.0, -34.0))
        self.assertEqual(parse_noaa_heliographic_location("N08W45"), (8.0, 45.0))
        self.assertIsNone(parse_noaa_heliographic_location("INVALID"))

        ars = [
            {"region": "14501", "location": "S10E88", "x_flare_prob": 30, "m_flare_prob": 60, "area": 400},
            {"region": "14502", "location": "N14W22", "x_flare_prob": 10, "m_flare_prob": 35, "area": 250},
        ]
        label, lat, lon = pick_target_active_region(ars)
        self.assertEqual(label, "AR 14502")
        self.assertEqual((lat, lon), (14.0, 22.0))

    def test_html_dashboard_renders_solo_filter_and_sunpy_context_card(self) -> None:
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        sci_ctx = {
            "context_only": True,
            "excluded_from_risk": True,
            "hek_summary": {"available": True, "counts": {"FL": 3, "AR": 2, "CH": 1}, "sample_classes": ["C1.6"]},
            "hmi_sharp": {"available": True, "harpnum": 9901, "noaa_ars": "14584"},
            "solo_cdaweb_mag": {"available": True, "median_bt_nt": 8.4, "max_bt_nt": 14.2},
        }
        snap = build_report_snapshot(
            run_id="run-sunpy-ext",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            science_context=sci_ctx,
        )
        htm = render_html_dashboard(snap, asset_prefix="./", static_mode=True)
        self.assertIn('data-filter="solo"', htm)
        self.assertIn("SunPy Deep-Space &amp; AR Context", htm)
        self.assertIn("3 FL", htm)
        self.assertIn("HARP 9901", htm)
        self.assertIn("8.4 nT", htm)

    def test_goes_xrs_temp_em_summary_and_quiet_threshold(self) -> None:
        rows = [
            {"timestamp": "2026-12-04T10:00:00Z", "temperature": 11.2, "emission_measure": 1.4e49},
            {"timestamp": "2026-12-04T10:01:00Z", "temperature": float("nan"), "emission_measure": 1.0e49},
            {"timestamp": "2026-12-04T10:02:00Z", "temperature": 9.8, "emission_measure": 8.5e48},
        ]
        summary = summarize_goes_temp_em_rows(rows)
        self.assertTrue(summary["available"])
        self.assertEqual(summary["sample_count"], 2)
        self.assertEqual(summary["peak_temperature_mk"], 11.2)
        self.assertEqual(summary["latest_temperature_mk"], 9.8)
        self.assertEqual(summary["peak_emission_measure_cm3"], 1.4e49)
        self.assertEqual(summary["peak_time_utc"], "2026-12-04T10:00:00+00:00")

        quiet_records = [
            {"timestamp": "2026-12-04T10:00:00Z", "flux_short": 1.0e-8, "flux_long": 2.0e-7},
            {"timestamp": "2026-12-04T10:01:00Z", "flux_short": 1.1e-8, "flux_long": 2.5e-7},
        ]
        plate, meta = compute_goes_xrs_temperature_em(quiet_records)
        self.assertIsNone(plate)
        self.assertFalse(meta["available"])
        self.assertIn("No flare-level GOES XRS flux", str(meta.get("reason") or ""))

    def test_hmi_reprojection_fits_discovery_and_missing_cache(self) -> None:
        import os
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            fits_dir = Path(td) / "fits"
            out_dir = Path(td) / "out"
            plates, meta = acquire_hmi_reprojection_plates(out_dir, fits_dir)
            self.assertEqual(plates, [])
            self.assertFalse(meta["available"])

            fits_dir.mkdir(parents=True, exist_ok=True)
            (fits_dir / "hmi.sharp_cea_720s.fits").write_bytes(b"sharp")
            (fits_dir / "aia_cutout_171.fits").write_bytes(b"cutout")
            old_mag = fits_dir / "hmi.m_45s_nrt.old.magnetogram.fits"
            new_mag = fits_dir / "hmi.m_45s_nrt.new.magnetogram.fits"
            old_mag.write_bytes(b"old")
            new_mag.write_bytes(b"new")
            os.utime(old_mag, (1000.0, 1000.0))
            os.utime(new_mag, (2000.0, 2000.0))

            picked = find_latest_hmi_magnetogram_fits(fits_dir)
            self.assertEqual(picked, new_mag)

    def test_lyra_lytaf_row_filtering(self) -> None:
        rows = [
            {"timestamp": "2026-12-04T09:59:00Z", "ch1": 1.0},
            {"timestamp": "2026-12-04T10:05:00Z", "ch1": 9.9},
            {"timestamp": "2026-12-04T10:15:00Z", "ch1": 1.2},
        ]
        events = [
            {"begin_time": "2026-12-04T10:00:00Z", "end_time": "2026-12-04T10:10:00Z", "event_type": "SAA"},
        ]
        kept, removed = filter_lyra_rows_with_lytaf(rows, events)
        self.assertEqual(removed, 1)
        self.assertEqual(len(kept), 2)
        self.assertEqual([r["ch1"] for r in kept], [1.0, 1.2])

    def test_suvi_catalog_entries_and_html_filters(self) -> None:
        keys = {e["key"]: e for e in imagery_mod._IMAGERY_CATALOG}
        self.assertIn("suvi_195", keys)
        self.assertIn("suvi_304", keys)
        self.assertEqual(keys["suvi_195"]["quicklook_urls"], [SUVI_SWPC_QUICKLOOK_URLS[195]])
        self.assertEqual(keys["suvi_304"]["quicklook_urls"], [SUVI_SWPC_QUICKLOOK_URLS[304]])

        now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        sci_ctx = {
            "context_only": True,
            "excluded_from_risk": True,
            "goes_xrs_tem": {
                "available": True,
                "peak_temperature_mk": 12.4,
                "peak_emission_measure_cm3": 1.5e49,
            },
            "hmi_reprojection": {
                "available": True,
                "projection_codes": ["CEA", "ARC"],
                "rotation_model": "rigid",
            },
            "lyra": {"available": True, "lytaf": {"available": True, "event_count": 3}},
        }
        snap = build_report_snapshot(
            run_id="run-suvi-tem",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            science_context=sci_ctx,
        )
        htm = render_html_dashboard(snap, asset_prefix="./", static_mode=True)
        self.assertIn('data-filter="suvi"', htm)
        self.assertIn('data-filter="goes"', htm)
        self.assertIn("12.4 MK", htm)
        self.assertIn("CEA + ARC (rigid)", htm)
        self.assertIn("3 artifact event(s)", htm)

    def test_word_boundary_truncation_and_expandable_notes(self) -> None:
        from solar_mission_control.reporting.html_report import _format_expandable_text, _truncate_words

        sample = "Faint CME observed to the NE in SOHO LASCO C2/C3 and STEREO-A COR2 without cutting words"
        short = _truncate_words(sample, 42)
        self.assertTrue(short.endswith("..."))
        self.assertFalse(short.endswith("SO..."))
        self.assertNotIn("  ", short)

        long_msg = " ".join(["bulletin"] * 50)
        expanded_html = _format_expandable_text(long_msg, preview_chars=120)
        self.assertIn('<details class="note-expand">', expanded_html)
        self.assertIn(long_msg, expanded_html)

    def test_sharp_helicity_twist_rates_and_pil_mask_diagnostics(self) -> None:
        import numpy as np
        from solar_mission_control.providers.sunpy.sharp import compute_pil_mask_diagnostics

        class _FakeBlock(list):
            colnames = ["T_REC", "HARPNUM", "NOAA_ARS", "USFLUX", "CAR_ROT", "MEANJZH", "MEANALP", "MEANSHR", "MEANGAM", "R_VALUE"]

            def show(self):  # type: ignore[no-untyped-def]
                return self

        res = {
            "jsoc": _FakeBlock([
                {
                    "T_REC": "2026.12.04_10:00:00_TAI",
                    "HARPNUM": 2001,
                    "NOAA_ARS": "14588",
                    "USFLUX": 1.0e22,
                    "CAR_ROT": 2317,
                    "MEANJZH": 0.012,
                    "MEANALP": 0.045,
                    "MEANSHR": 34.0,
                    "MEANGAM": 40.0,
                    "R_VALUE": 3.85,
                },
                {
                    "T_REC": "2026.12.04_12:00:00_TAI",
                    "HARPNUM": 2001,
                    "NOAA_ARS": "14588",
                    "USFLUX": 9.8e21,
                    "CAR_ROT": 2317,
                    "MEANJZH": 0.018,
                    "MEANALP": 0.060,
                    "MEANSHR": 38.0,
                    "MEANGAM": 42.0,
                    "R_VALUE": 4.10,
                },
            ])
        }
        chosen = _select_best_sharp_record(res, [{"region": "14588", "m_flare_prob": 40, "x_flare_prob": 10}])
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["meanjzh"], 0.018)
        self.assertEqual(chosen["meanalp"], 0.060)
        self.assertEqual(chosen["r_value"], 4.10)
        self.assertEqual(chosen["evolution_window_hours"], 2.0)
        self.assertEqual(chosen["d_meanshr_deg_per_hr"], 2.0)
        self.assertEqual(chosen["d_meangam_deg_per_hr"], 1.0)
        self.assertLess(chosen["d_usflux_pct_per_hr"], 0.0)

        dipole = np.zeros((16, 16), dtype=float)
        dipole[:, :8] = 500.0
        dipole[:, 8:] = -500.0
        pil = compute_pil_mask_diagnostics(dipole, threshold_g=150.0, dilation_px=1)
        self.assertTrue(pil["available"])
        self.assertGreater(pil["pil_pixel_count"], 0)
        self.assertGreater(pil["pil_unsigned_flux_mx"], 0.0)
        self.assertGreater(pil["pil_max_grad_g_per_mm"], 0.0)

    def test_flare_history_and_radio_burst_triggers(self) -> None:
        from solar_mission_control.providers.noaa.alerts import extract_radio_burst_triggers
        from solar_mission_control.science.flare_history import summarize_flare_history

        now = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)
        flares = [
            {"peak_time": (now - timedelta(hours=3)).isoformat(), "class_type": "M2.5"},
            {"peak_time": (now - timedelta(hours=10)).isoformat(), "class_type": "C4.0"},
            {"peak_time": (now - timedelta(hours=40)).isoformat(), "class_type": "X1.0"},
        ]
        fh = summarize_flare_history(flares, reference_time=now)
        self.assertEqual(fh["c_count_24h"], 1)
        self.assertEqual(fh["m_count_24h"], 1)
        self.assertEqual(fh["x_count_24h"], 0)
        self.assertEqual(fh["m_plus_count_72h"], 2)
        self.assertEqual(fh["cumulative_flare_index_24h"], 29.0)
        self.assertEqual(fh["strongest_class_24h"], "M2.5")

        alerts = [
            {"product_id": "ALTTP2", "issue_datetime": (now - timedelta(hours=2)).isoformat(), "message": "ALERT: Type II Radio Emission"},
            {"product_id": "ALTTP3", "issue_datetime": (now - timedelta(hours=1)).isoformat(), "message": "ALERT: Type III Radio Emission"},
        ]
        rb = extract_radio_burst_triggers(alerts, reference_time=now)
        self.assertTrue(rb["type_ii_active"])
        self.assertTrue(rb["type_iii_active"])
        self.assertEqual(rb["type_ii_count"], 1)
        self.assertEqual(rb["type_iii_count"], 1)

    def test_render_reprojected_hmi_png_dark_nan_and_hidden_axes(self) -> None:
        import tempfile
        from pathlib import Path
        import matplotlib.axes
        import numpy as np
        from solar_mission_control.providers.sunpy.hmi_reproject import _render_reprojected_hmi_png

        class _FakeCoord:
            def __init__(self) -> None:
                self.axislabel = "Stonyhurst Longitude"
                self.ticks_visible = True
                self.ticklabel_visible = True

            def set_axislabel(self, val: str) -> None:
                self.axislabel = val

            def set_ticks_visible(self, val: bool) -> None:
                self.ticks_visible = val

            def set_ticklabel_visible(self, val: bool) -> None:
                self.ticklabel_visible = val

        class _FakeFrame:
            def __init__(self) -> None:
                self.color = None

            def set_color(self, val: str) -> None:
                self.color = val

        class _FakeCoords(list):
            def __init__(self) -> None:
                super().__init__([_FakeCoord(), _FakeCoord()])
                self.frame = _FakeFrame()

        class _FakeWCSAxes(matplotlib.axes.Axes):
            def __init__(self, *args, **kwargs) -> None:
                super().__init__(*args, **kwargs)
                self.coords = _FakeCoords()

        captured = {"cmap": None, "overlay": [_FakeCoord(), _FakeCoord()]}

        class _FakeMap:
            def __init__(self) -> None:
                self.data = np.array([[np.nan, 10.0], [-10.0, np.nan]], dtype=float)

            def _as_mpl_axes(self):
                return _FakeWCSAxes, {}

            def plot(self, axes=None, cmap=None):
                captured["cmap"] = cmap
                return axes.imshow(self.data, cmap=cmap)

            def draw_grid(self, axes=None, **kwargs):
                return captured["overlay"]

        with tempfile.TemporaryDirectory() as td:
            out_png = Path(td) / "cea.png"
            _render_reprojected_hmi_png(
                _FakeMap(),
                out_png,
                "SDO/HMI Carrington CEA Map [Test]",
                "2026-12-05T09:00:00+00:00",
                grid_spacing_deg=30.0,
                figsize=(9.6, 5.4),
            )
            self.assertTrue(out_png.is_file())
            self.assertTrue(out_png.read_bytes().startswith(b"\x89PNG"))
            self.assertIsNotNone(captured["cmap"])
            bad_rgba = tuple(captured["cmap"].get_bad())
            self.assertAlmostEqual(bad_rgba[0], 11 / 255.0, places=2)
            self.assertAlmostEqual(bad_rgba[1], 19 / 255.0, places=2)
            self.assertAlmostEqual(bad_rgba[2], 34 / 255.0, places=2)
            for c in captured["overlay"]:
                self.assertEqual(c.axislabel, "")
                self.assertFalse(c.ticks_visible)
                self.assertFalse(c.ticklabel_visible)

    def test_render_reprojected_hmi_png_jp2_uses_uint8_norm(self) -> None:
        import tempfile
        from pathlib import Path
        import matplotlib.axes
        import matplotlib.colors as mcolors
        import numpy as np
        from solar_mission_control.providers.sunpy.hmi_reproject import _render_reprojected_hmi_png

        class _FakeWCSAxes(matplotlib.axes.Axes):
            pass

        captured: dict[str, object] = {}

        class _FakeMap:
            def __init__(self) -> None:
                self.data = np.array([[120.0, 135.0], [128.0, 140.0]], dtype=float)

            def _as_mpl_axes(self):
                return _FakeWCSAxes, {}

            def plot(self, axes=None, cmap=None, norm=None):
                captured["cmap"] = cmap
                captured["norm"] = norm
                return axes.imshow(self.data, cmap=cmap, norm=norm)

            def draw_grid(self, axes=None, **kwargs):
                return None

        with tempfile.TemporaryDirectory() as td:
            out_png = Path(td) / "cea_jp2.png"
            _render_reprojected_hmi_png(
                _FakeMap(),
                out_png,
                "SDO/HMI Carrington CEA Map [SunPy Reproject / HV JP2]",
                "2026-12-05T11:28:53+00:00",
                grid_spacing_deg=30.0,
                figsize=(9.6, 5.4),
                is_jp2=True,
            )
            self.assertTrue(out_png.is_file())
            self.assertIsInstance(captured.get("norm"), mcolors.Normalize)
            self.assertEqual(captured["norm"].vmin, 0.0)
            self.assertEqual(captured["norm"].vmax, 255.0)

    def test_hmi_reprojection_uses_helioviewer_jp2_and_jsoc_fallback_when_cache_empty(self) -> None:
        import tempfile
        from datetime import datetime, timezone
        from pathlib import Path
        from types import ModuleType, SimpleNamespace
        from unittest.mock import patch
        import solar_mission_control.providers.sunpy.hmi_reproject as reproj_mod
        import solar_mission_control.providers.sunpy.imagery as imagery_mod

        with tempfile.TemporaryDirectory() as td:
            fits_dir = Path(td) / "fits"
            out_dir = Path(td) / "out"

            # 1. Offline mode (default): zero network calls, returns unavailable
            with patch.object(imagery_mod, "_download_helioviewer_jp2") as dl_mock, \
                 patch.object(reproj_mod, "_fetch_hmi_magnetogram_fits_fallback") as fits_mock:
                plates, meta = acquire_hmi_reprojection_plates(out_dir, fits_dir)
                self.assertEqual(plates, [])
                self.assertFalse(meta["available"])
                dl_mock.assert_not_called()
                fits_mock.assert_not_called()

            # 2. Online mode with empty cache: Tier 2 downloads Helioviewer HMI JP2 (sourceId=19)
            class _FakeReprojMap:
                date = SimpleNamespace(to_datetime=lambda tz=None: datetime(2026, 12, 5, 11, 28, 53, tzinfo=timezone.utc))
                observer_coordinate = "earth"

                def reproject_to(self, header):
                    return self

            fake_u = SimpleNamespace(deg=1)
            fake_skycoord = lambda *a, **kw: SimpleNamespace(
                transform_to=lambda frame: SimpleNamespace(lon=SimpleNamespace(to_value=lambda unit: 150.0), lat=SimpleNamespace(to_value=lambda unit: 0.35))
            )
            fake_astropy = ModuleType("astropy")
            fake_astropy_coords = ModuleType("astropy.coordinates")
            fake_astropy_coords.SkyCoord = fake_skycoord  # type: ignore[attr-defined]
            fake_astropy_units = ModuleType("astropy.units")
            fake_astropy_units.deg = 1  # type: ignore[attr-defined]
            fake_sunpy = ModuleType("sunpy")
            fake_sunpy_coords = ModuleType("sunpy.coordinates")
            fake_sunpy_coords.frames = SimpleNamespace(  # type: ignore[attr-defined]
                HeliographicStonyhurst="HGS",
                HeliographicCarrington=lambda **kw: "HGC",
            )
            fake_sunpy_coords.propagate_with_solar_surface = lambda **kw: imagery_mod._quiet_sunpy_map_metadata()  # type: ignore[attr-defined]

            def fake_hv_dl(source_id, dest_jp2, **kwargs):
                dest_jp2.parent.mkdir(parents=True, exist_ok=True)
                dest_jp2.write_bytes(b"\x00\x00\x00\x0cjP  " + b"\x00" * 100)
                return dest_jp2, None

            render_calls = []

            def fake_render(rmap, dest_png, badge, obs_iso, *, grid_spacing_deg, figsize=(8.0, 8.0), is_jp2=False):
                render_calls.append((badge, is_jp2))
                dest_png.parent.mkdir(parents=True, exist_ok=True)
                dest_png.write_bytes(b"\x89PNG\r\n\x1a\n")

            with patch.dict(
                "sys.modules",
                {
                    "astropy": fake_astropy,
                    "astropy.coordinates": fake_astropy_coords,
                    "astropy.units": fake_astropy_units,
                    "sunpy": fake_sunpy,
                    "sunpy.coordinates": fake_sunpy_coords,
                },
            ), \
                 patch.object(imagery_mod, "_download_helioviewer_jp2", side_effect=fake_hv_dl) as dl_mock, \
                 patch.object(reproj_mod, "_fetch_hmi_magnetogram_fits_fallback") as fits_mock, \
                 patch.object(imagery_mod, "_load_sunpy_map", return_value=_FakeReprojMap()), \
                 patch.object(reproj_mod, "build_hmi_cea_header", return_value={}), \
                 patch.object(reproj_mod, "build_ar_postel_header", return_value={}), \
                 patch.object(reproj_mod, "_render_reprojected_hmi_png", side_effect=fake_render):
                plates, meta = acquire_hmi_reprojection_plates(
                    out_dir,
                    fits_dir,
                    network_enabled=True,
                    jsoc_email="ops@example.org",
                )

            dl_mock.assert_called_once()
            self.assertEqual(dl_mock.call_args[0][0], 19)
            fits_mock.assert_not_called()
            self.assertTrue(meta["available"])
            self.assertEqual(meta["source_input"], "helioviewer_jp2")
            self.assertEqual(len(plates), 2)
            self.assertTrue(all(is_jp2 for _, is_jp2 in render_calls))
            self.assertIn("Helioviewer HMI JP2", plates[0]["source"])

            # 3. If Tier 2 Helioviewer fails, Tier 3 invokes _fetch_hmi_magnetogram_fits_fallback with jsoc_email
            (fits_dir / "sdo_hmi_magnetogram_reproject.jp2").unlink(missing_ok=True)
            with patch.object(imagery_mod, "_download_helioviewer_jp2", return_value=(None, "down")), \
                 patch.object(reproj_mod, "_fetch_hmi_magnetogram_fits_fallback", return_value=None) as fits_mock:
                plates2, meta2 = acquire_hmi_reprojection_plates(
                    out_dir,
                    fits_dir,
                    network_enabled=True,
                    jsoc_email="ops@example.org",
                )
            fits_mock.assert_called_once_with(fits_dir, jsoc_email="ops@example.org")
            self.assertFalse(meta2["available"])
