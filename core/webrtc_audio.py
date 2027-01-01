"""Optional local WebRTC DSP. Each instance belongs to one microphone stream."""
import threading
import numpy as np


class Duplex:
    def __init__(self, delay_ms=60):
        from livekit import rtc
        self.rtc = rtc
        self.module = rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=True,
                                                high_pass_filter=True)
        self.module.set_stream_delay_ms(max(0, min(500, int(delay_ms))))
        self.lock = threading.Lock()
        self.pending = [bytearray(), bytearray()]
        self.output = bytearray(320)

    def _push(self, data, reverse):
        buf = self.pending[int(reverse)]
        buf.extend(data)
        process = self.module.process_reverse_stream if reverse else self.module.process_stream
        for i in range(0, len(buf) - 319, 320):
            frame = self.rtc.AudioFrame(bytearray(buf[i:i + 320]), 16000, 1, 160)
            process(frame)
            if not reverse:
                self.output.extend(bytes(frame.data))
        del buf[:len(buf) // 320 * 320]

    def playback(self, data):
        # Windows output is mono int16 at 24 kHz. Feed the far end at 16 kHz.
        samples = np.frombuffer(data, dtype=np.int16)
        if len(samples) >= 3:
            signal = np.interp(np.arange(0, len(samples), 1.5), np.arange(len(samples)), samples)
            with self.lock:
                self._push(signal.astype(np.int16).tobytes(), True)

    def clear(self):
        with self.lock:
            self.pending[0].clear()
            self.output = bytearray(320)

    def capture(self, data):
        with self.lock:
            self._push(data.tobytes(), False)
            n = data.nbytes
            result = np.frombuffer(self.output[:n], dtype=np.int16).reshape(data.shape)
            del self.output[:n]
            return result
