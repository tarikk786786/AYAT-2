"""No real camera: deterministic single-flight, revocation and mailbox tests."""
import threading
import time
import unittest
from core.camera_preview import CameraPreview, MAX_FRAME


class CameraPreviewTests(unittest.TestCase):
    def wait(self, predicate):
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.005)
        self.fail("camera fixture did not reach expected state")

    def test_single_flight_latest_frame_and_revoke(self):
        granted = [True]
        running, release, closed = threading.Event(), threading.Event(), threading.Event()
        def frames(stop, allowed):
            try:
                yield b"first"
                yield b"x"*(MAX_FRAME+1)
                yield b"latest"
                running.set()
                release.wait(2)
                yield b"late"
            finally:
                closed.set()
        camera = CameraPreview(lambda: granted[0], frames)
        self.assertTrue(camera.start())
        self.assertTrue(running.wait(1))
        self.assertFalse(camera.start())
        self.assertEqual(camera.poll(), ("live", b"latest"))
        self.assertEqual(camera.poll(), ("live", None))
        granted[0] = False
        self.assertEqual(camera.poll(), ("blocked", None))
        release.set()
        self.assertTrue(closed.wait(1))
        camera._thread.join(1)
        self.assertEqual(camera.poll(), ("blocked", None))
        self.assertFalse(camera.start())

    def test_denied_failed_and_explicit_stop(self):
        def denied(): raise OSError()
        camera = CameraPreview(denied, lambda *_: self.fail("must not open"))
        self.assertFalse(camera.start())
        self.assertEqual(camera.poll(), ("blocked", None))
        def failure(*_):
            raise RuntimeError("fixture camera busy")
        camera = CameraPreview(lambda: True, failure)
        self.assertTrue(camera.start())
        camera._thread.join(1)
        self.assertEqual(camera.poll(), ("unavailable", None))
        camera.stop()
        self.assertEqual(camera.poll(), ("off", None))
