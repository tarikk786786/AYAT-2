import unittest
from core.telemetry_history import TelemetryHistory, MAX_POINTS


class TelemetryHistoryTests(unittest.TestCase):
    def test_actual_samples_gaps_and_zero(self):
        h = TelemetryHistory()
        self.assertTrue(h.ingest({"sample_at": 100, "cpu": 0, "gpu": -1}, 100))
        self.assertEqual(h.latest("cpu"), 0)
        self.assertIsNone(h.latest("gpu"))
        self.assertFalse(h.ingest({"sample_at": 100, "cpu": 88}, 101))
        h.ingest({"sample_at": 102, "cpu": 20}, 102)
        h.ingest({"sample_at": 104}, 104)
        h.ingest({"sample_at": 106, "cpu": 60}, 106)
        self.assertEqual(len(h.series("cpu")), 2)
        self.assertEqual(h.series("cpu")[-1][-1], (1.0,.6))
        h.ingest({"sample_at": 120, "cpu": 80}, 120)
        self.assertEqual(len(h.series("cpu")), 3)
        self.assertFalse(h.ingest({"sample_at": 120, "cpu": 80}, 130))
        self.assertIsNone(h.latest("cpu"))

    def test_bounds_future_invalid_and_range(self):
        h = TelemetryHistory()
        self.assertFalse(h.ingest({"sample_at": 11}, 10))
        self.assertFalse(h.ingest({"sample_at": 10}, 9))
        self.assertFalse(h.ingest({"sample_at": float("nan")}, 10))
        for stamp in range(12, 700):
            h.ingest({"sample_at": stamp, "cpu": 25, "mem": True, "disk": 101}, stamp)
        self.assertLessEqual(len(h._rows), MAX_POINTS)
        self.assertIsNone(h.latest("mem"))
        self.assertIsNone(h.latest("disk"))
        self.assertTrue(all(0 <= x <= 1 and 0 <= y <= 1 for s in h.series("cpu", 60) for x,y in s))
        self.assertGreater(sum(map(len,h.series("cpu", 300))), sum(map(len,h.series("cpu", 60))))
        with self.assertRaises(ValueError):
            h.series("cpu", 600)
