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
