"""Unit tests verifying SunPy Fido failures & blank renders fall back cleanly to NASA SDO Direct."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests import conftest  # noqa: F401
from solar_mission_control.providers.sunpy import imagery as imagery_mod


class _TinyJpegDownload(SimpleNamespace):
    pass


def _write_dummy_jpg(path: Path) -> None:
    from PIL import Image, ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (64, 64), (5, 5, 5))
    draw = ImageDraw.Draw(img)
    draw.ellipse((12, 12, 52, 52), fill=(250, 140, 20))
    img.save(path, "JPEG", quality=90)


def _write_blank_png(path: Path) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (256, 256), (0, 0, 0))
    img.save(path, "PNG", compress_level=0)


class TestSunpySdoFallback(unittest.TestCase):
    def test_fido_failure_falls_back_to_nasa_sdo_direct(self) -> None:
        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }

        def fake_dl(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            _write_dummy_jpg(Path(dest_path))
            return _TinyJpegDownload(
                ok=True,
                path=Path(dest_path),
                observation_time_utc="2026-11-27T18:00:00+00:00",
                error=None,
            )

        with tempfile.TemporaryDirectory() as td:
            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=RuntimeError("VSO timeout")), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", return_value=(None, None, "offline")), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    Path(td) / "out",
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                )

        sdo_items = [it for it in acquired if it["category"] == "sdo"]
        self.assertGreaterEqual(len(sdo_items), 5)
        self.assertEqual(status["fits_rendered_count"], 0)
        self.assertEqual(status["sdo_fallback_count"], len(sdo_items))
        for it in sdo_items:
            self.assertEqual(it["method"], "sdo_direct_fallback")
            self.assertEqual(it["source"], "NASA SDO Direct (SunPy Fallback)")
            self.assertIn("VSO timeout", str(it.get("fallback_reason") or ""))

    def test_blank_sunpy_fits_render_rejected_and_uses_sdo_direct(self) -> None:
        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }

        def fake_blank_fido(entry, dest_png, fits_cache_dir, jsoc_email=""):
            _write_blank_png(Path(dest_png))
            return "2026-11-27T18:00:00+00:00", "SunPy Fido / VSO 3h sampled", None

        def fake_dl(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            _write_dummy_jpg(Path(dest_path))
            return _TinyJpegDownload(
                ok=True,
                path=Path(dest_path),
                observation_time_utc="2026-11-27T18:00:00+00:00",
                error=None,
            )

        with tempfile.TemporaryDirectory() as td:
            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=fake_blank_fido), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", return_value=(None, None, "offline")), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    Path(td) / "out",
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                )

        sdo_193 = next(it for it in acquired if it["key"] == "sdo_aia_193")
        self.assertEqual(status["fits_rendered_count"], 0)
        self.assertEqual(sdo_193["method"], "sdo_direct_fallback")
        self.assertEqual(sdo_193["source"], "NASA SDO Direct (SunPy Fallback)")
        self.assertIn("blank", str(sdo_193.get("fallback_reason") or "").lower())

    def test_configure_logging_disables_propagation_to_prevent_duplicates(self) -> None:
        import logging
        from solar_mission_control.core.logging_config import configure_logging

        root_logger = logging.getLogger()
        captured: list[logging.LogRecord] = []

        class _CaptureHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                captured.append(record)

        handler = _CaptureHandler()
        root_logger.addHandler(handler)
        try:
            smc_logger = configure_logging("INFO")
            self.assertFalse(smc_logger.propagate)
            child = logging.getLogger("solar_mission_control.providers.sunpy.imagery")
            child.info("test-no-duplicate")
            self.assertEqual(captured, [])
        finally:
            root_logger.removeHandler(handler)

    def test_jsoc_single_latest_avoids_slicing_and_narrows_by_t_rec(self) -> None:
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        import solar_mission_control.providers.sunpy.imagery as imagery_mod

        class _FakeBlock:
            colnames = ["T_REC"]

            def __init__(self, rows: list[dict[str, str]]) -> None:
                self._rows = rows

            def __len__(self) -> int:
                return len(self._rows)

            def __getitem__(self, idx):  # type: ignore[no-untyped-def]
                if isinstance(idx, slice):
                    raise AssertionError("JSOC result must never be sliced")
                return self._rows[idx]

        class _FakeResult(list):
            def __init__(self, blocks, file_num: int) -> None:  # type: ignore[no-untyped-def]
                super().__init__(blocks)
                self.file_num = file_num

        discovery_res = _FakeResult(
            [_FakeBlock([{"T_REC": "2026.11.29_13:00:00_TAI"}, {"T_REC": "2026.11.29_13:45:00_TAI"}])],
            file_num=2,
        )
        narrow_res = _FakeResult([_FakeBlock([{"T_REC": "2026.11.29_13:45:00_TAI"}])], file_num=1)

        latest_dt = imagery_mod._latest_fido_timestamp(discovery_res)
        self.assertEqual(latest_dt, datetime(2026, 11, 29, 13, 44, 23, tzinfo=timezone.utc))

        calls: list[tuple] = []

        class _FakeFido:
            @staticmethod
            def search(*args):  # type: ignore[no-untyped-def]
                calls.append(args)
                return discovery_res if len(calls) == 1 else narrow_res

        fake_u = SimpleNamespace(
            hour=timedelta(hours=1),
            minute=timedelta(minutes=1),
            second=timedelta(seconds=1),
        )
        fake_time = lambda dt: dt
        fake_a = SimpleNamespace(
            Time=lambda s, e: ("Time", s, e),
            Sample=lambda val: ("Sample", val),
            jsoc=SimpleNamespace(
                Series=lambda s: ("Series", s),
                Segment=lambda seg: ("Segment", seg),
                Notify=lambda em: ("Notify", em),
            ),
        )
        selected = imagery_mod._search_jsoc_single_latest(
            _FakeFido,
            fake_a,
            fake_u,
            fake_time,
            series="hmi.M_45s_nrt",
            segment="magnetogram",
            hours=6,
            sample_min=45,
            end=datetime(2026, 11, 29, 14, 0, 0, tzinfo=timezone.utc),
            jsoc_email="ops@example.org",
        )
        self.assertIs(selected, narrow_res)
        self.assertEqual(len(calls), 2)
        self.assertEqual(
            calls[1][0],
            (
                "Time",
                datetime(2026, 11, 29, 13, 44, 13, tzinfo=timezone.utc),
                datetime(2026, 11, 29, 13, 44, 33, tzinfo=timezone.utc),
            ),
        )
        self.assertEqual(calls[1][2], ("Segment", "magnetogram"))

    def test_run_with_hard_timeout_returns_promptly_without_waiting_for_stuck_thread(self) -> None:
        import concurrent.futures
        import time

        def _stuck() -> None:
            time.sleep(5.0)

        t0 = time.monotonic()
        with self.assertRaises(concurrent.futures.TimeoutError):
            imagery_mod.run_with_hard_timeout(_stuck, 0.1)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 1.0)
        self.assertEqual(
            imagery_mod.run_with_hard_timeout(lambda *, timeout_seconds: timeout_seconds, 1.0, timeout_seconds=20),
            20,
        )

    def test_lasco_vso_search_omits_sample_and_jsoc_and_widens_window(self) -> None:
        from datetime import datetime, timedelta, timezone

        calls: list[tuple] = []

        class _FakeResult(list):
            def __init__(self, rows, file_num: int) -> None:  # type: ignore[no-untyped-def]
                super().__init__(rows)
                self.file_num = file_num

        class _FakeFido:
            @staticmethod
            def search(*args):  # type: ignore[no-untyped-def]
                calls.append(args)
                if len(calls) < 3:
                    return _FakeResult([], file_num=0)
                return _FakeResult([[{"DATE-OBS": "2026-12-04T18:00:00Z"}]], file_num=1)

        fake_u = SimpleNamespace(hour=timedelta(hours=1))
        fake_a = SimpleNamespace(
            Time=lambda s, e: ("Time", s, e),
            Instrument=SimpleNamespace(lasco=("Instrument", "LASCO")),
            Detector=SimpleNamespace(c2=("Detector", "C2"), c3=("Detector", "C3")),
            Sample=lambda val: (_ for _ in ()).throw(AssertionError("a.Sample must not be used for LASCO")),
            Physobs=SimpleNamespace(intensity=("Physobs", "intensity")),
            jsoc=SimpleNamespace(Series=lambda s: ("Series", s)),
        )
        end = datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)
        selected, src = imagery_mod._search_lasco_vso_latest(
            _FakeFido,
            fake_a,
            fake_u,
            detector="C2",
            end=end,
        )
        self.assertIsNotNone(selected)
        self.assertEqual(src, "SunPy Fido / VSO 96h")
        self.assertEqual(len(calls), 3)
        expected_hours = [2, 24, 96]
        for idx, call in enumerate(calls):
            self.assertEqual(call[0], ("Time", end - timedelta(hours=expected_hours[idx]), end))
            self.assertEqual(call[1], ("Instrument", "LASCO"))
            self.assertEqual(call[2], ("Detector", "C2"))
            self.assertEqual(len(call), 3)

    def test_lasco_falls_back_to_helioviewer_jp2_with_honest_provenance(self) -> None:
        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }

        def fake_fido_plate(entry, dest_png, fits_cache_dir, jsoc_email=""):
            if entry["key"] == "lasco_c2":
                _write_dummy_jpg(Path(dest_png))
                Path(dest_png).write_bytes(Path(dest_png).read_bytes() + b"\x00" * 2048)
                return "2026-12-04T18:12:00+00:00", "SunPy Map / Helioviewer JP2 (Quicklook)", None
            return None, None, "No matching VSO/JSOC FITS records in search window"

        def fake_dl(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            _write_dummy_jpg(Path(dest_path))
            return _TinyJpegDownload(
                ok=True,
                path=Path(dest_path),
                observation_time_utc="2026-12-04T18:15:00+00:00",
                error=None,
            )

        with tempfile.TemporaryDirectory() as td:
            from datetime import datetime, timezone

            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=fake_fido_plate), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", return_value=(None, None, "offline")), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    Path(td) / "out",
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                    reference_time=datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc),
                )

        c2 = next(it for it in acquired if it["key"] == "lasco_c2")
        self.assertEqual(c2["method"], "sunpy_helioviewer_jp2")
        self.assertEqual(c2["source"], "SunPy Map / Helioviewer JP2 (Quicklook)")
        self.assertEqual(status["helioviewer_jp2_count"], 1)
        self.assertEqual(status["fits_rendered_count"], 0)

    def test_download_helioviewer_jp2_validates_signature_and_parses_xml_header(self) -> None:
        import requests

        bad_resp = SimpleNamespace(status_code=200, content=b'{"error":"no image"}' * 300)
        good_payload = b"\x00\x00\x00\x0cjP  \r\n\x87\n" + b"\x00" * 4096

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "fits" / "lasco_c2_helioviewer.jp2"
            with patch.object(requests, "get", return_value=bad_resp):
                path, err = imagery_mod._download_helioviewer_jp2(4, dest)
                self.assertIsNone(path)
                self.assertIn("not a valid JP2", str(err))

            good_resp = SimpleNamespace(status_code=200, content=good_payload)
            with patch.object(requests, "get", return_value=good_resp):
                path, err = imagery_mod._download_helioviewer_jp2(4, dest)
                self.assertIsNone(err)
                self.assertEqual(path, dest)
                self.assertTrue(dest.is_file())

        raw_xml_jp2 = (
            b"\x00\x00\x00\x0cjP  "
            b"<meta><fits>"
            b"<TELESCOP>SOHO</TELESCOP>"
            b"<INSTRUME>LASCO</INSTRUME>"
            b"<DETECTOR>C2</DETECTOR>"
            b"<CRPIX1>512.5</CRPIX1>"
            b"<NAXIS1>1024</NAXIS1>"
            b"<HISTORY>ignored</HISTORY>"
            b"</fits></meta>"
        )
        hdr = imagery_mod._parse_jp2_fits_xml_header(raw_xml_jp2)
        self.assertEqual(hdr["TELESCOP"], "SOHO")
        self.assertEqual(hdr["INSTRUME"], "LASCO")
        self.assertEqual(hdr["DETECTOR"], "C2")
        self.assertEqual(hdr["CRPIX1"], 512.5)
        self.assertEqual(hdr["NAXIS1"], 1024)
        self.assertNotIn("HISTORY", hdr)

    def test_solo_eui_fido_timeout_uses_helioviewer_jp2_fallback(self) -> None:
        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }

        def fake_hv_jp2(entry, dest_png, fits_cache_dir, timeout_seconds=20):
            if entry["key"] == "solo_eui_fsi174":
                _write_dummy_jpg(Path(dest_png))
                Path(dest_png).write_bytes(Path(dest_png).read_bytes() + b"\x00" * 2048)
                return "2026-12-04T18:10:00+00:00", "SunPy Map / Helioviewer JP2 (Quicklook)", None
            return None, None, "offline"

        def fake_dl(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            _write_dummy_jpg(Path(dest_path))
            return _TinyJpegDownload(
                ok=True,
                path=Path(dest_path),
                observation_time_utc="2026-12-04T18:15:00+00:00",
                error=None,
            )

        with tempfile.TemporaryDirectory() as td:
            from datetime import datetime, timezone

            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=RuntimeError("SOAR timeout")), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", side_effect=fake_hv_jp2), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    Path(td) / "out",
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                    reference_time=datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc),
                )

        eui_174 = next(it for it in acquired if it["key"] == "solo_eui_fsi174")
        self.assertEqual(eui_174["method"], "sunpy_helioviewer_jp2")
        self.assertEqual(eui_174["source"], "SunPy Map / Helioviewer JP2 (Quicklook)")
        self.assertEqual(status["helioviewer_jp2_count"], 1)

    def test_stale_sunpy_fits_over_24h_falls_back_to_fresher_source(self) -> None:
        from datetime import datetime, timezone

        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }
        ref_now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

        def fake_stale_fido(entry, dest_png, fits_cache_dir, jsoc_email=""):
            _write_dummy_jpg(Path(dest_png))
            Path(dest_png).write_bytes(Path(dest_png).read_bytes() + b"\x00" * 2048)
            return "2026-12-03T12:00:00+00:00", "SunPy Fido / VSO 72h sampled", None

        def fake_hv_jp2(entry, dest_png, fits_cache_dir, timeout_seconds=20):
            if entry["key"] == "solo_eui_fsi174":
                _write_dummy_jpg(Path(dest_png))
                Path(dest_png).write_bytes(Path(dest_png).read_bytes() + b"\x00" * 2048)
                return "2026-12-05T00:00:55+00:00", "SunPy Map / ROB SWHV JP2 (Quicklook)", None
            return None, None, "offline"

        def fake_dl(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            _write_dummy_jpg(Path(dest_path))
            return _TinyJpegDownload(
                ok=True,
                path=Path(dest_path),
                observation_time_utc="2026-12-05T11:45:00+00:00",
                error=None,
            )

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=fake_stale_fido), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", side_effect=fake_hv_jp2), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    out_dir,
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                    reference_time=ref_now,
                )
            self.assertEqual(list(out_dir.glob(".*.stale.png")), [])

        sdo_193 = next(it for it in acquired if it["key"] == "sdo_aia_193")
        self.assertEqual(sdo_193["method"], "sdo_direct_fallback")
        self.assertEqual(sdo_193["source"], "NASA SDO Direct (SunPy Fallback)")
        self.assertIn("stale", str(sdo_193.get("fallback_reason") or "").lower())

        eui_174 = next(it for it in acquired if it["key"] == "solo_eui_fsi174")
        self.assertEqual(eui_174["method"], "sunpy_helioviewer_jp2")
        self.assertEqual(eui_174["source"], "SunPy Map / ROB SWHV JP2 (Quicklook)")
        self.assertIn("stale", str(eui_174.get("fallback_reason") or "").lower())
        self.assertEqual(status["fits_rendered_count"], 0)

    def test_stale_sunpy_fits_restored_when_all_fallbacks_fail(self) -> None:
        from datetime import datetime, timezone

        env = {
            "sunpy_available": True,
            "sunpy_version": "7.1.2",
            "astropy_version": "6.1.0",
            "fido_available": True,
            "error": None,
        }
        ref_now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

        def fake_stale_fido(entry, dest_png, fits_cache_dir, jsoc_email=""):
            _write_dummy_jpg(Path(dest_png))
            Path(dest_png).write_bytes(Path(dest_png).read_bytes() + b"\x00" * 2048)
            return "2026-12-04T00:00:00+00:00", "SunPy Fido / VSO 72h sampled", None

        def fake_dl_fail(key, url, dest_path, timeout_seconds=20, network_enabled=True):
            return _TinyJpegDownload(ok=False, path=None, observation_time_utc=None, error="HTTP 503")

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            with patch.object(imagery_mod, "_check_sunpy_env", return_value=env), \
                 patch.object(imagery_mod, "_try_sunpy_fido_plate", side_effect=fake_stale_fido), \
                 patch.object(imagery_mod, "_try_helioviewer_jp2_plate", return_value=(None, None, "offline")), \
                 patch.object(imagery_mod, "download_image", side_effect=fake_dl_fail):
                acquired, status = imagery_mod.acquire_solar_imagery(
                    out_dir,
                    Path(td) / "fits",
                    network_enabled=True,
                    enable_sunpy=True,
                    enable_stereo=False,
                    reference_time=ref_now,
                )
            self.assertEqual(list(out_dir.glob(".*.stale.png")), [])

            sdo_193 = next(it for it in acquired if it["key"] == "sdo_aia_193")
            self.assertEqual(sdo_193["method"], "sunpy_fido_fits")
            self.assertEqual(sdo_193["source"], "SunPy Fido / VSO 72h sampled")
            self.assertTrue(Path(sdo_193["staged_path"]).is_file())
            self.assertGreater(status["fits_rendered_count"], 0)

    def test_helioviewer_jp2_prefers_rob_swhv_first_for_solo_eui(self) -> None:
        import requests

        called_urls: list[str] = []
        good_payload = b"\x00\x00\x00\x0cjP  \r\n\x87\n" + b"\x00" * 4096

        def fake_get(url, params=None, timeout=20):
            called_urls.append(url)
            if "swhv.oma.be" in url:
                return SimpleNamespace(status_code=503, content=b"down")
            return SimpleNamespace(status_code=200, content=good_payload)

        entry = {"key": "solo_eui_fsi174", "title": "Solar Orbiter / EUI FSI 174 A", "sunpy_kind": "solo_eui"}
        with tempfile.TemporaryDirectory() as td:
            dest_png = Path(td) / "out" / "solo_eui_fsi174.png"
            fits_dir = Path(td) / "fits"
            with patch.object(requests, "get", side_effect=fake_get), \
                 patch.object(imagery_mod, "_render_fits_with_sunpy", return_value="2026-12-05T00:00:55+00:00"):
                obs_iso, src_label, err = imagery_mod._try_helioviewer_jp2_plate(entry, dest_png, fits_dir)

        self.assertIsNone(err)
        self.assertEqual(obs_iso, "2026-12-05T00:00:55+00:00")
        self.assertEqual(src_label, "SunPy Map / Helioviewer JP2 (Quicklook)")
        self.assertEqual(len(called_urls), 2)
        self.assertIn("swhv.oma.be", called_urls[0])
        self.assertIn("api.helioviewer.org", called_urls[1])

    def test_crop_solo_eui_map_zooms_to_1_55_rsun(self) -> None:
        try:
            from astropy.coordinates import Helioprojective
            import astropy.units as u
            import numpy as np
        except ImportError:
            self.skipTest("astropy not installed")

        captured: dict[str, object] = {}

        class _FakeEuiMap:
            rsun_obs = 1131.255788 * u.arcsec
            coordinate_frame = Helioprojective(observer="earth", obstime="2026-12-05T00:00:55Z")
            meta = {"RSUN_ARC": 1131.255788}
            data = np.ones((3072, 3040), dtype=float)

            def submap(self, bottom_left, top_right=None):
                captured["bl"] = bottom_left
                captured["tr"] = top_right
                return SimpleNamespace(data=np.ones((800, 800), dtype=float))

        cropped = imagery_mod._crop_solo_eui_map(_FakeEuiMap(), fov_rsun=1.55)
        self.assertEqual(cropped.data.shape, (800, 800))
        expected = 1.55 * 1131.255788
        self.assertAlmostEqual(float(captured["bl"].Tx.to_value(u.arcsec)), -expected, places=2)
        self.assertAlmostEqual(float(captured["tr"].Tx.to_value(u.arcsec)), expected, places=2)
        self.assertAlmostEqual(float(captured["bl"].Ty.to_value(u.arcsec)), -expected, places=2)
        self.assertAlmostEqual(float(captured["tr"].Ty.to_value(u.arcsec)), expected, places=2)

    def test_try_sunpy_fido_plate_skips_fetch_when_selected_record_is_stale(self) -> None:
        from datetime import datetime, timedelta, timezone
        from types import ModuleType

        stale_dt = datetime.now(timezone.utc) - timedelta(hours=87)
        fetch_called = False

        class _FakeFido:
            @staticmethod
            def search(*args, **kwargs):
                return [[1]]

            @staticmethod
            def fetch(*args, **kwargs):
                nonlocal fetch_called
                fetch_called = True
                return []

        class _FakeTime:
            @staticmethod
            def now():
                return datetime.now(timezone.utc)

        fake_astropy = ModuleType("astropy")
        fake_astropy_time = ModuleType("astropy.time")
        fake_astropy_time.Time = _FakeTime  # type: ignore[attr-defined]
        fake_astropy_units = ModuleType("astropy.units")
        fake_astropy_units.hour = timedelta(hours=1)  # type: ignore[attr-defined]
        fake_astropy_units.minute = timedelta(minutes=1)  # type: ignore[attr-defined]
        fake_astropy_units.day = timedelta(days=1)  # type: ignore[attr-defined]
        fake_astropy_units.angstrom = 1  # type: ignore[attr-defined]
        fake_sunpy = ModuleType("sunpy")
        fake_sunpy_net = ModuleType("sunpy.net")
        fake_sunpy_net.Fido = _FakeFido  # type: ignore[attr-defined]
        fake_sunpy_net.attrs = SimpleNamespace(  # type: ignore[attr-defined]
            Time=lambda s, e: ("Time", s, e),
            Instrument=SimpleNamespace(hmi=("Instrument", "HMI")),
            Physobs=SimpleNamespace(los_magnetic_field=("Physobs", "los"), intensity=("Physobs", "int")),
            Sample=lambda val: ("Sample", val),
            jsoc=SimpleNamespace(
                Series=lambda s: ("Series", s),
                Segment=lambda seg: ("Segment", seg),
                Notify=lambda em: ("Notify", em),
            ),
        )

        entry = {"key": "sdo_hmi_magnetogram", "title": "SDO/HMI Magnetogram", "sunpy_kind": "hmi_mag"}
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(
                "sys.modules",
                {
                    "astropy": fake_astropy,
                    "astropy.time": fake_astropy_time,
                    "astropy.units": fake_astropy_units,
                    "sunpy": fake_sunpy,
                    "sunpy.net": fake_sunpy_net,
                },
            ), \
                 patch.object(imagery_mod, "_search_jsoc_single_latest", return_value=[[{"T_REC": "stale"}]]), \
                 patch.object(imagery_mod, "_latest_fido_timestamp", return_value=stale_dt):
                obs, src, err = imagery_mod._try_sunpy_fido_plate(
                    entry,
                    Path(td) / "hmi.png",
                    Path(td) / "fits",
                    jsoc_email="ops@example.org",
                )

        self.assertFalse(fetch_called)
        self.assertIsNone(obs)
        self.assertIsNone(src)
        self.assertIn("stale", str(err).lower())
