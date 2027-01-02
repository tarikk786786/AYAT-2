"""Local-only single-flight preview: one camera worker, one latest-frame mailbox."""
from __future__ import annotations

import threading

MAX_FRAME = 2 * 1024 * 1024


class CameraPreview:
    def __init__(self, permitted, frames):
        self._permitted = permitted
        self._frames = frames
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._stop.set()
        self._thread = None
        self._state = "off"
        self._frame = None

    def allowed(self):
        try:
            return self._permitted() is True
        except Exception:
            return False

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            if not self.allowed():
                self._state = "blocked"
                return False
            self._stop.clear()
            self._state = "opening"
            self._frame = None
            self._thread = threading.Thread(target=self._run, daemon=True, name="ayat-camera-preview")
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            self._stop.set()
            self._frame = None
            self._state = "off"

    def poll(self):
        with self._lock:
            if self._state in ("opening", "live") and not self.allowed():
                self._stop.set()
                self._state = "blocked"
                self._frame = None
            state, data = self._state, self._frame
            self._frame = None
            return state, data

    def _run(self):
        failed = False
        iterator = None
        try:
            if not self.allowed() or self._stop.is_set():
                return
            iterator = iter(self._frames(self._stop, self.allowed))
            for data in iterator:
                with self._lock:
                    if self._stop.is_set() or not self.allowed():
                        break
                    if isinstance(data, bytes) and 0 < len(data) <= MAX_FRAME:
                        self._frame = data
                        self._state = "live"
        except Exception:
            failed = True
        finally:
            try:
                if iterator is not None and hasattr(iterator, "close"):
                    iterator.close()
            except Exception:
                failed = True
            with self._lock:
                self._frame = None
                if self._state != "off":
                    self._state = ("blocked" if not self.allowed() else
                                   "unavailable" if failed or not self._stop.is_set() else "off")
                self._stop.set()


def camera_frames(stop, allowed, *, camera_index=0):
    """Decode no external images; open only selected local camera on worker."""
    import cv2
    import platform
    cap = None
    try:
        if stop.is_set() or not allowed():
            return
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        cap = cv2.VideoCapture(camera_index, backend)
        if not cap.isOpened():
            cap.release()
            cap = None
            if stop.is_set() or not allowed():
                return
            cap = cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            return
        # Never request a second camera index; bound resolution and frame rate.
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)
        while not stop.wait(.083) and allowed():
            ok, frame = cap.read()
            if not ok or frame is None:
                return
            if stop.is_set() or not allowed():
                return
            h, w = frame.shape[:2]
            if max(w, h) > 960:
                scale = 960 / max(w, h)
                frame = cv2.resize(frame, (max(1, int(w*scale)), max(1, int(h*scale))))
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if ok:
                yield buf.tobytes()
    finally:
        if cap is not None:
            cap.release()
