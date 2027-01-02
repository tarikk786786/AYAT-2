"""Telemetry and wake resets are independent of physical devices or API keys."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from core.network_rate import NetworkRate
from core.wake_word import WakeWordDetector


def counters(sent, received):
    return SimpleNamespace(bytes_sent=sent, bytes_recv=received)


class NetworkRateTests(unittest.TestCase):
    def test_measured_traffic_and_idle_are_distinct_from_unavailable(self):
        rate = NetworkRate()
        self.assertIsNone(rate.update(counters(0, 0), 1))
        self.assertEqual(rate.update(counters(1024**2, 1024**2), 3), 1.0)
        self.assertEqual(rate.update(counters(1024**2, 1024**2), 4), 0.0)

    def test_missing_or_reset_counters_recover_without_negative_rate(self):
        rate = NetworkRate()
        self.assertIsNone(rate.update(counters(500, 800), 1))
        self.assertIsNone(rate.update(None, 2))
        self.assertIsNone(rate.update(counters(900, 1000), 3))
        self.assertIsNone(rate.update(counters(10, 20), 4))
        self.assertGreater(rate.update(counters(20, 30), 5), 0)

    def test_nonmonotonic_clock_or_invalid_counters(self):
        rate = NetworkRate()
        rate.update(counters(10, 10), 2)
        self.assertIsNone(rate.update(counters(20, 20), 1))
        self.assertIsNone(rate.update(counters(-1, 0), 3))
        self.assertIsNone(rate.update(counters(100, 100), 4))


class WakeResetTests(unittest.TestCase):
    def test_reset_during_inference_rejects_stale_detection(self):
        entered, resume = threading.Event(), threading.Event()
        callback = Mock()
        detector = WakeWordDetector(callback)
        detector._running = True

        def predict(frame):
            entered.set()
            if not resume.wait(2):
                raise RuntimeError("test timeout")
            return {"hey_ayat": 1.0}

        detector._model = Mock(predict=predict)
        with patch("core.wake_word._mic_allowed", return_value=True):
            detector.feed(np.ones(1280, dtype=np.int16))
            worker = threading.Thread(target=detector._loop, daemon=True)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                detector.feed(np.ones(1280, dtype=np.int16))
                detector.reset()
                self.assertTrue(detector._queue.empty())
                resume.set()
                detector._queue.put_nowait(None)
                worker.join(2)
                self.assertFalse(worker.is_alive())
                callback.assert_not_called()
            finally:
                resume.set()
                detector.stop()
                worker.join(2)

    def test_reset_during_template_inference_rejects_stale_detection(self):
        entered, resume = threading.Event(), threading.Event()
        callback = Mock()
        detector = WakeWordDetector(callback)
        detector._running = True
        detector._tmpl_vec = np.ones(48, dtype=np.float32) / np.sqrt(48)

        def extract(_):
            entered.set()
            if not resume.wait(2):
                raise RuntimeError("test timeout")
            return detector._tmpl_vec

        with patch("core.wake_word._mic_allowed", return_value=True), \
                patch("core.wake_word._extract_wake_vec", side_effect=extract):
            detector.feed(np.full(16000, 1000, dtype=np.int16))
            worker = threading.Thread(target=detector._loop_template, daemon=True)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                detector.reset()
                resume.set()
                detector._queue.put_nowait(None)
                worker.join(2)
                self.assertFalse(worker.is_alive())
                callback.assert_not_called()
            finally:
                resume.set()
                detector.stop()
                worker.join(2)
