"""Small audio helpers (pure numpy, no audio device needed, so they are easy to test)."""
import numpy as np


def rms(block):
    samples = np.frombuffer(block, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0


def apply_gain(block, gain):
    """Boost (or reduce) the volume of a 16-bit mono block, with clipping protection."""
    if abs(gain - 1.0) < 0.01:
        return block
    samples = np.frombuffer(block, dtype=np.int16).astype(np.float32) * gain
    return np.clip(samples, -32768, 32767).astype(np.int16).tobytes()


class NoiseGate:
    """Silences blocks below a threshold, but keeps passing audio for a few blocks after speech
    (hold time) so word endings are not chopped. Used ONLY for wake-word detection."""

    def __init__(self, hold_blocks=3):
        self.hold_blocks = hold_blocks
        self.hold = 0

    def reset(self):
        self.hold = 0

    def process(self, block, threshold):
        if threshold <= 0:
            return block
        if rms(block) >= threshold:
            self.hold = self.hold_blocks
            return block
        if self.hold > 0:
            self.hold -= 1
            return block
        return bytes(len(block))
