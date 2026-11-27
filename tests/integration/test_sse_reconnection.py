import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.streaming.event_bus import EventBus
from solar_mission_control.streaming.sse import iter_sse_chunks


class TestSseReconnection(unittest.TestCase):
    def test_last_event_id_replays_only_missed_events_and_cleans_up(self):
        bus = EventBus()
        e1 = bus.publish("snapshot_published", {"seq": 1})
        _ = bus.publish("risk_changed", {"seq": 2})
        _ = bus.publish("l1_source_switched", {"seq": 3})

        chunks = list(iter_sse_chunks(bus, last_event_id=e1.event_id, max_events=2))
        joined = b"".join(chunks).decode("utf-8")
        self.assertIn("event: risk_changed", joined)
        self.assertIn("event: l1_source_switched", joined)
        self.assertNotIn("ev-1\n", joined)
        self.assertEqual(bus.subscriber_count(), 0)
