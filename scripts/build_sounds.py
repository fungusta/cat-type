"""Synthesize Cat Type's paw taps and meows into assets/sounds.

Every sound is generated from scratch here, so the files are original work
dedicated to the public domain (CC0 1.0). Run it again to rebuild them:

    python scripts/build_sounds.py
"""

from __future__ import annotations

import io
import math
import random
import sys
import wave
from pathlib import Path


SAMPLE_RATE = 22_050
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOUNDS_DIR = PROJECT_ROOT / "assets" / "sounds"

# (name, body pitch in Hz, decay in seconds, noise seed, peak level)
PAW_TAPS = (
    ("paw-tap-1", 175.0, 0.022, 11, 0.34),
    ("paw-tap-2", 160.0, 0.026, 23, 0.32),
    ("paw-tap-3", 190.0, 0.020, 37, 0.33),
    ("paw-tap-4", 150.0, 0.028, 41, 0.31),
)
PAW_STOMP = ("paw-stomp", 112.0, 0.050, 53, 0.42)

# (name, start/peak/end pitch in Hz, duration in seconds, breath seed)
MEOWS = (
    ("meow-1", (520.0, 760.0, 430.0), 0.62, 101),
    ("meow-2", (600.0, 840.0, 520.0), 0.48, 202),
    ("meow-3", (470.0, 690.0, 380.0), 0.74, 303),
)


def _one_pole_lowpass(samples: list[float], cutoff: float) -> list[float]:
    alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff / SAMPLE_RATE)
    filtered: list[float] = []
    state = 0.0
    for sample in samples:
        state += alpha * (sample - state)
        filtered.append(state)
    return filtered


def _normalize(samples: list[float], peak: float) -> list[float]:
    loudest = max(abs(sample) for sample in samples) or 1.0
    return [sample * peak / loudest for sample in samples]


def paw_tap(pitch: float, decay: float, seed: int, peak: float) -> list[float]:
    """A soft pad landing on a key: a muffled thump with a felt-like brush."""
    rng = random.Random(seed)
    length = int(SAMPLE_RATE * max(0.07, decay * 3.2))
    noise = _one_pole_lowpass([rng.uniform(-1.0, 1.0) for _ in range(length)], 1_400.0)
    samples: list[float] = []
    for index in range(length):
        t = index / SAMPLE_RATE
        # The pitch sags slightly as the pad squashes, like a cushion.
        body = math.sin(2.0 * math.pi * pitch * t * (1.0 - 0.9 * t))
        body *= math.exp(-t / decay)
        brush = noise[index] * math.exp(-t / (decay * 0.35))
        attack = min(1.0, t / 0.002)
        samples.append(attack * (0.8 * body + 0.45 * brush))
    # Round the corners off so a tap never clicks.
    samples = _one_pole_lowpass(samples, 2_600.0)
    fade = int(SAMPLE_RATE * 0.01)
    for offset in range(fade):
        samples[-1 - offset] *= offset / fade
    return _normalize(samples, peak)


def _formant_gain(frequency: float, formants: tuple[tuple[float, float, float], ...]) -> float:
    return sum(
        weight / (1.0 + ((frequency - centre) / width) ** 2)
        for centre, width, weight in formants
    )


def _mix(a: float, b: float, amount: float) -> float:
    return a + (b - a) * amount


def meow(pitches: tuple[float, float, float], duration: float, seed: int) -> list[float]:
    """A small 'mi-aow': a voiced pitch glide whose vowel opens then rounds."""
    rng = random.Random(seed)
    start, top, end = pitches
    length = int(SAMPLE_RATE * duration)
    breath = _one_pole_lowpass([rng.uniform(-1.0, 1.0) for _ in range(length)], 3_000.0)
    # Formants (centre Hz, bandwidth Hz, weight) for "i" -> "a" -> "o".
    vowels = (
        ((380.0, 120.0, 1.0), (2_250.0, 260.0, 0.55), (3_000.0, 400.0, 0.25)),
        ((900.0, 160.0, 1.0), (1_450.0, 220.0, 0.70), (2_700.0, 400.0, 0.20)),
        ((520.0, 140.0, 1.0), (900.0, 180.0, 0.55), (2_500.0, 400.0, 0.10)),
    )
    harmonics = 14
    phases = [0.0] * harmonics
    vibrato_phase = rng.uniform(0.0, 2.0 * math.pi)
    samples: list[float] = []
    for index in range(length):
        progress = index / length
        t = index / SAMPLE_RATE
        # Rise for the first third, then fall away, with eased corners.
        if progress < 0.32:
            glide = 0.5 - 0.5 * math.cos(math.pi * progress / 0.32)
            f0 = _mix(start, top, glide)
        else:
            glide = 0.5 - 0.5 * math.cos(math.pi * (progress - 0.32) / 0.68)
            f0 = _mix(top, end, glide)
        f0 *= 1.0 + 0.012 * math.sin(2.0 * math.pi * 5.5 * t + vibrato_phase)

        if progress < 0.4:
            vowel = tuple(
                tuple(_mix(a, b, progress / 0.4) for a, b in zip(first, second))
                for first, second in zip(vowels[0], vowels[1])
            )
        else:
            vowel = tuple(
                tuple(_mix(a, b, (progress - 0.4) / 0.6) for a, b in zip(first, second))
                for first, second in zip(vowels[1], vowels[2])
            )

        voiced = 0.0
        for harmonic in range(harmonics):
            frequency = f0 * (harmonic + 1)
            phases[harmonic] += 2.0 * math.pi * frequency / SAMPLE_RATE
            if frequency < SAMPLE_RATE / 2 - 500:
                gain = _formant_gain(frequency, vowel) / (harmonic + 1) ** 0.6
                voiced += gain * math.sin(phases[harmonic])

        attack = min(1.0, t / 0.06)
        release = min(1.0, (duration - t) / 0.16)
        envelope = attack * release * (0.85 + 0.15 * math.sin(math.pi * progress))
        samples.append(envelope * (voiced + 0.06 * breath[index]))
    return _normalize(_one_pole_lowpass(samples, 4_500.0), 0.5)


def wav_bytes(samples: list[float]) -> bytes:
    pcm = bytearray()
    for sample in samples:
        value = max(-32_767, min(32_767, round(sample * 32_767)))
        pcm += value.to_bytes(2, "little", signed=True)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(bytes(pcm))
    return buffer.getvalue()


def render_all() -> dict[str, bytes]:
    sounds = {
        name: wav_bytes(paw_tap(pitch, decay, seed, peak))
        for name, pitch, decay, seed, peak in (*PAW_TAPS, PAW_STOMP)
    }
    sounds.update(
        {
            name: wav_bytes(meow(pitches, duration, seed))
            for name, pitches, duration, seed in MEOWS
        }
    )
    return sounds


def main(output: Path = SOUNDS_DIR) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name, data in render_all().items():
        (output / f"{name}.wav").write_bytes(data)
        print(f"Wrote {output / name}.wav ({len(data):,} bytes)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else SOUNDS_DIR)
