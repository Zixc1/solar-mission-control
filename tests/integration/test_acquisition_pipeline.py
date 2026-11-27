import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from tests import conftest  # noqa: F401
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.core.clock import fixed_clock


class TestAcquisitionPipeline(unittest.TestCase):
    def test_core_acquisition_persists_raw_archive_and_publishes_state(self):
        with tempfile.TemporaryDirectory() as td:
            at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            cfg = load_config(cli_overrides={"general": {"runtime_dir": f"{td}/rt"}, "publication": {"write_pdf": False, "include_plots": False}})
            app = SolarMissionControlApp(cfg)
            try:
                def _fake_get(url, params=None, timeout=None):
                    r = MagicMock(status_code=200, headers={"Last-Modified": "Sun, 10 May 2026 11:59:00 GMT", "Content-Type": "application/json"})
                    if "xrays" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T11:58:00Z", "satellite": 18, "energy": "0.1-0.8nm", "flux": 1.2e-6}]
                    elif "protons" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T11:58:00Z", "satellite": 18, "energy": ">=10 MeV", "flux": 0.4}]
                    elif "rtsw_wind" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T11:58:00Z", "source": "DSCOVR", "proton_speed": 430.0, "proton_density": 5.0, "active": True}]
                    elif "rtsw_mag" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T11:58:00Z", "source": "DSCOVR", "bz_gsm": -2.0, "bt": 5.0, "active": True}]
                    elif "planetary-k-index-forecast" in url:
                        r.json.return_value = []
                    elif "planetary-k-index" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T09:00:00Z", "kp_index": 2.3, "observed": "observed"}]
                    elif "kyoto-dst" in url:
                        r.json.return_value = [{"time_tag": "2026-05-10T11:00:00Z", "dst": -15.0}]
                    else:
                        r.json.return_value = []
                    r.content = b"[]"
                    return r

                app.transport.session.get = _fake_get  # type: ignore[method-assign]
                with fixed_clock(at):
                    pub, _ = app.run_cycle(include_science_context=False)
                self.assertTrue(pub.snapshot.data["risk"]["available"])
                raw_files = list((Path(td) / "rt" / "private" / "raw_archive").rglob("*.metadata.json"))
                self.assertGreater(len(raw_files), 0)
                self.assertTrue((Path(td) / "rt" / "published" / "current.json").is_file())
            finally:
                app.close()
