"""Optional paw taps and the odd meow while the cat types.

Sounds are short WAV files in ``assets/sounds``. Volume is applied to the
samples themselves, so every platform plays the same bytes the same way:

* Windows: the standard library's ``winsound``, asynchronously from files.
* macOS: ``NSSound`` through PyObjC, which Cat Type already bundles.
* Linux: ``pw-play``, ``paplay`` or ``aplay``, whichever is installed.

Nothing here may break typing: any failure turns sound off quietly.
"""

from __future__ import annotations

import array
import io
import math
import queue
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol


PAW_TAP_SOUNDS = ("paw-tap-1", "paw-tap-2", "paw-tap-3", "paw-tap-4")
PAW_STOMP_SOUND = "paw-stomp"
MEOW_SOUNDS = ("meow-1", "meow-2", "meow-3")
ALL_SOUNDS = (*PAW_TAP_SOUNDS, PAW_STOMP_SOUND, *MEOW_SOUNDS)
PREVIEW_SOUND = PAW_TAP_SOUNDS[0]
LINUX_PLAY_COMMANDS = (
    ("pw-play",),
    ("paplay",),
    ("aplay", "-q"),
)


def volume_gain(percent: float) -> float:
    """Map the 0-100 slider to a gain that sounds even across its travel."""
    fraction = min(100.0, max(0.0, float(percent))) / 100.0
    return fraction * fraction


def scale_wav(data: bytes, gain: float) -> bytes:
    """Return 16-bit PCM WAV ``data`` with every sample multiplied by ``gain``."""
    with wave.open(io.BytesIO(data), "rb") as source:
        params = source.getparams()
        frames = source.readframes(params.nframes)
    if params.sampwidth != 2:
        raise ValueError("Cat Type sounds must be 16-bit PCM")
    samples = array.array("h")
    samples.frombytes(frames)
    if sys.byteorder == "big":
        samples.byteswap()
    gain = max(0.0, gain)
    for index, sample in enumerate(samples):
        samples[index] = max(-32_768, min(32_767, round(sample * gain)))
    if sys.byteorder == "big":
        samples.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setparams(params)
        target.writeframes(samples.tobytes())
    return output.getvalue()


class SoundChooser:
    """Decide which sound, if any, a keystroke makes.

    Taps are rate-limited so fast typing stays a soft patter instead of a
    buzz. A meow becomes possible only after a quiet cooldown, then each
    keystroke has a small chance of one, so meows stay rare and unpredictable.
    """

    TAP_INTERVAL_SECONDS = 0.045
    MEOW_COOLDOWN_SECONDS = 45.0
    MEOW_CHANCE = 1 / 300

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._last_tap_at = -math.inf
        self._meow_ready_at: float | None = None

    def reset(self) -> None:
        self._last_tap_at = -math.inf
        self._meow_ready_at = None

    def choose(self, now: float, paw: str) -> str | None:
        if self._meow_ready_at is None:
            self._meow_ready_at = now + self.MEOW_COOLDOWN_SECONDS
        if now >= self._meow_ready_at and self._rng.random() < self.MEOW_CHANCE:
            self._meow_ready_at = now + self.MEOW_COOLDOWN_SECONDS
            self._last_tap_at = now
            return self._rng.choice(MEOW_SOUNDS)
        if now - self._last_tap_at < self.TAP_INTERVAL_SECONDS:
            return None
        self._last_tap_at = now
        if paw == "stomp":
            return PAW_STOMP_SOUND
        return self._rng.choice(PAW_TAP_SOUNDS)


class SoundBank:
    """The sound files, scaled to the current volume on first use."""

    def __init__(self, sounds_dir: Path, names: Sequence[str] = ALL_SOUNDS) -> None:
        self._raw = {name: (sounds_dir / f"{name}.wav").read_bytes() for name in names}
        self._gain = volume_gain(100)
        self._scaled: dict[str, bytes] = {}

    def set_volume(self, percent: float) -> None:
        gain = volume_gain(percent)
        if gain != self._gain:
            self._gain = gain
            self._scaled.clear()

    @property
    def silent(self) -> bool:
        return self._gain <= 0.0

    def duration(self, name: str) -> float:
        with wave.open(io.BytesIO(self._raw[name]), "rb") as sound:
            return sound.getnframes() / sound.getframerate()

    def data(self, name: str) -> bytes:
        scaled = self._scaled.get(name)
        if scaled is None:
            scaled = self._scaled[name] = scale_wav(self._raw[name], self._gain)
        return scaled


class SoundPlayer(Protocol):
    def play(self, name: str) -> None: ...

    def set_volume(self, percent: float) -> None: ...

    def close(self) -> None: ...


class NullSoundPlayer:
    """Used where no way to play sound exists; everything is a no-op."""

    def play(self, name: str) -> None:
        pass

    def set_volume(self, percent: float) -> None:
        pass

    def close(self) -> None:
        pass


class QueuedSoundPlayer:
    """Play sounds one at a time on a daemon thread.

    One sound plays while at most one more waits; anything beyond that is
    dropped, so a burst of keys can never build up a backlog of late taps.
    """

    def __init__(
        self,
        bank: SoundBank,
        backend: Callable[[str, bytes], None],
    ) -> None:
        self._bank = bank
        self._backend = backend
        self._pending: queue.Queue[tuple[str, bytes] | None] = queue.Queue(maxsize=1)
        self._closed = False
        self._thread = threading.Thread(
            target=self._run, name="cat-type-sounds", daemon=True
        )
        self._thread.start()

    def play(self, name: str) -> None:
        if self._closed or self._bank.silent:
            return
        try:
            self._pending.put_nowait((name, self._bank.data(name)))
        except queue.Full:
            pass

    def set_volume(self, percent: float) -> None:
        self._bank.set_volume(percent)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        while True:
            try:
                self._pending.get_nowait()
            except queue.Empty:
                break
        self._pending.put(None)

    def _run(self) -> None:
        while True:
            item = self._pending.get()
            if item is None:
                return
            try:
                self._backend(*item)
            except Exception:
                # A missing device or a busy mixer must never stop typing.
                pass


class _ScaledFiles:
    """Scaled copies of the sounds in a private temp folder, for players
    that can only play from a file."""

    def __init__(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="cat-type-sounds-"))
        self._written: dict[str, bytes] = {}

    def path(self, name: str, data: bytes) -> Path:
        path = self.folder / f"{name}.wav"
        # The bank hands out the same bytes object until the volume changes.
        if self._written.get(name) is not data:
            path.write_bytes(data)
            self._written[name] = data
        return path

    def cleanup(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)


class WindowsSoundPlayer:
    """Play with ``winsound`` asynchronously; each call returns in about a
    millisecond. A new sound stops the one before, which suits quick taps,
    so taps wait politely while a meow finishes instead."""

    def __init__(
        self,
        bank: SoundBank,
        play_sound: Callable[[str | None, int], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        import winsound

        self._bank = bank
        self._play_sound = play_sound or winsound.PlaySound
        self._flags = winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        self._clock = clock
        self._files = _ScaledFiles()
        self._meow_until = 0.0
        self._closed = False

    def play(self, name: str) -> None:
        if self._closed or self._bank.silent:
            return
        now = self._clock()
        is_meow = name in MEOW_SOUNDS
        if not is_meow and now < self._meow_until:
            return
        try:
            path = self._files.path(name, self._bank.data(name))
            self._play_sound(str(path), self._flags)
        except Exception:
            return
        if is_meow:
            self._meow_until = now + self._bank.duration(name)

    def set_volume(self, percent: float) -> None:
        self._bank.set_volume(percent)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._play_sound(None, 0)
        except Exception:
            pass
        self._files.cleanup()


class _CommandBackend:
    """Play through a command-line player, from scaled copies in a temp folder."""

    def __init__(self, command: Sequence[str]) -> None:
        self._command = tuple(command)
        self._files = _ScaledFiles()

    def __call__(self, name: str, data: bytes) -> None:
        subprocess.run(
            [*self._command, str(self._files.path(name, data))],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )

    def cleanup(self) -> None:
        self._files.cleanup()


class CommandSoundPlayer(QueuedSoundPlayer):
    def __init__(self, bank: SoundBank, command: Sequence[str]) -> None:
        self._command_backend = _CommandBackend(command)
        super().__init__(bank, self._command_backend)

    def close(self) -> None:
        super().close()
        self._command_backend.cleanup()


class MacSoundPlayer:
    """Play with NSSound, which mixes overlapping sounds without blocking."""

    def __init__(self, bank: SoundBank) -> None:
        from AppKit import NSSound
        from Foundation import NSData

        self._bank = bank
        self._sound_class = NSSound
        self._data_class = NSData
        self._playing: list[object] = []
        self._closed = False

    def play(self, name: str) -> None:
        if self._closed or self._bank.silent:
            return
        try:
            data = self._bank.data(name)
            sound = self._sound_class.alloc().initWithData_(
                self._data_class.dataWithBytes_length_(data, len(data))
            )
            if sound is None:
                return
            # NSSound stops when released, so hold each one until it ends.
            self._playing = [item for item in self._playing if item.isPlaying()]
            self._playing.append(sound)
            sound.play()
        except Exception:
            pass

    def set_volume(self, percent: float) -> None:
        self._bank.set_volume(percent)

    def close(self) -> None:
        self._closed = True
        for sound in self._playing:
            try:
                sound.stop()
            except Exception:
                pass
        self._playing.clear()


def linux_play_command(
    which: Callable[[str], str | None] = shutil.which,
) -> tuple[str, ...] | None:
    for command in LINUX_PLAY_COMMANDS:
        executable = which(command[0])
        if executable:
            return (executable, *command[1:])
    return None


def create_sound_player(
    sounds_dir: Path,
    platform: str = sys.platform,
    which: Callable[[str], str | None] = shutil.which,
) -> SoundPlayer:
    """Return the best player for ``platform``, or a silent one if none works."""
    try:
        bank = SoundBank(sounds_dir)
        if platform == "win32":
            return WindowsSoundPlayer(bank)
        if platform == "darwin":
            return MacSoundPlayer(bank)
        command = linux_play_command(which)
        if command is not None:
            return CommandSoundPlayer(bank, command)
    except Exception:
        pass
    return NullSoundPlayer()


class TypingSounds:
    """What the app talks to: settings in, keystrokes in, sounds out."""

    def __init__(
        self,
        player_factory: Callable[[], SoundPlayer],
        chooser: SoundChooser | None = None,
    ) -> None:
        self._player_factory = player_factory
        self._player: SoundPlayer | None = None
        self._chooser = chooser or SoundChooser()
        self._enabled = False
        self._volume = 0.0

    @property
    def enabled(self) -> bool:
        return self._enabled

    def configure(self, enabled: bool, volume: float) -> None:
        if enabled and not self._enabled:
            self._chooser.reset()
        self._enabled = enabled
        self._volume = volume
        if self._player is not None:
            self._player.set_volume(volume)

    def on_key(self, now: float, paw: str) -> None:
        if not self._enabled:
            return
        name = self._chooser.choose(now, paw)
        if name is not None:
            self._ensure_player().play(name)

    def preview(self) -> None:
        """Play one tap so a person hears the volume they just chose."""
        if self._enabled:
            self._ensure_player().play(PREVIEW_SOUND)

    def close(self) -> None:
        if self._player is not None:
            self._player.close()
            self._player = None

    def _ensure_player(self) -> SoundPlayer:
        # Created on first use so Cat Type starts no faster or slower when
        # sound is off, which is the default.
        if self._player is None:
            self._player = self._player_factory()
            self._player.set_volume(self._volume)
        return self._player
