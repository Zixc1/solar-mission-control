import unittest
from datetime import datetime, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import TargetSemantics
from solar_mission_control.nowcasting.target_intervals import (
    dst_hourly_target,
    kp_future_complete_interval,
    kp_three_hour_bin,
)


class TestTargetIntervals(unittest.TestCase):
    def test_target_semantics_distinguished(self):
        issued = datetime(2026, 5, 10, 13, 20, tzinfo=timezone.utc)
        dst_ti = dst_hourly_target(issued, 1)
        self.assertEqual(dst_ti.semantics, TargetSemantics.DST_HOURLY_POINT.value)
        start, end = kp_three_hour_bin(issued)
        self.assertEqual(start.hour, 12)
        self.assertEqual(end.hour, 15)
        kp_ti = kp_future_complete_interval(issued, 3)
        self.assertEqual(kp_ti.semantics, TargetSemantics.KP_THREE_HOUR_INTERVAL.value)
        self.assertGreaterEqual(kp_ti.target_start, issued)
