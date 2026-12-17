import array
import io
import random
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock

from cat_settings import AppSettings
from typing_sounds import (
    ALL_SOUNDS,
    MEOW_SOUNDS,
    PAW_STOMP_SOUND,
    PAW_TAP_SOUNDS,
    NullSoundPlayer,
    QueuedSoundPlayer,
    SoundBank,
    SoundChooser,
    TypingSounds,
    create_sound_player,
    linux_play_command,
    scale_wav,
    volume_gain,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOUNDS_DIR = PROJECT_ROOT / "assets" / "sounds"


def samples_of(data: bytes) -> array.array:
    with wave.open(io.BytesIO(data), "rb") as source:
        frames = source.readframes(source.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def wav_of(values: list[int]) -> bytes:
    samples = array.array("h", values)
    if sys.byteorder == "big":
        samples.byteswap()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(22_050)
        output.writeframes(samples.tobytes())
    return buffer.getvalue()


class FixedRandom(random.Random):
    """random() returns a chosen value; choice() picks the first item."""

    def __init__(self, value: float) -> None:
        super().__init__(0)
        self.value = value

    def random(self) -> float:
        return self.value

    def choice(self, sequence):
        return sequence[0]


class SoundChooserTests(unittest.TestCase):
    def test_ordinary_keys_tap_and_enter_stomps(self) -> None:
        chooser = SoundChooser(FixedRandom(0.99))
        self.assertIn(chooser.choose(10.0, "left"), PAW_TAP_SOUNDS)
        self.assertEqual(chooser.choose(10.5, "stomp"), PAW_STOMP_SOUND)

    def test_taps_are_rate_limited_so_fast_typing_stays_soft(self) -> None:
        chooser = SoundChooser(FixedRandom(0.99))
        self.assertIsNotNone(chooser.choose(10.0, "left"))
        self.assertIsNone(chooser.choose(10.02, "right"))
        self.assertIsNotNone(chooser.choose(10.05, "right"))

    def test_no_meow_until_the_cooldown_has_passed(self) -> None:
        chooser = SoundChooser(FixedRandom(0.0))  # every roll would meow
        cooldown = SoundChooser.MEOW_COOLDOWN_SECONDS
        self.assertNotIn(chooser.choose(100.0, "left"), MEOW_SOUNDS)
        self.assertNotIn(chooser.choose(100.0 + cooldown - 1, "left"), MEOW_SOUNDS)
        self.assertIn(chooser.choose(100.0 + cooldown, "left"), MEOW_SOUNDS)
        # And the next one waits a full cooldown again.
        self.assertNotIn(chooser.choose(100.0 + cooldown + 1, "left"), MEOW_SOUNDS)

    def test_meows_are_rare_after_the_cooldown(self) -> None:
        chooser = SoundChooser(random.Random(7))
        # Ten minutes of steady typing, five keys a second.
        sounds = [chooser.choose(index / 5, "left") for index in range(5 * 600)]
        meows = sum(sound in MEOW_SOUNDS for sound in sounds)
        self.assertGreaterEqual(meows, 2)
        self.assertLessEqual(meows, 13)

    def test_reset_restarts_the_meow_cooldown(self) -> None:
        chooser = SoundChooser(FixedRandom(0.0))
        chooser.choose(0.0, "left")
        chooser.reset()
        cooldown = SoundChooser.MEOW_COOLDOWN_SECONDS
        self.assertNotIn(chooser.choose(cooldown + 1, "left"), MEOW_SOUNDS)


class VolumeTests(unittest.TestCase):
    def test_gain_follows_a_loudness_curve_and_clamps(self) -> None:
        self.assertEqual(volume_gain(0), 0.0)
        self.assertEqual(volume_gain(100), 1.0)
        self.assertAlmostEqual(volume_gain(50), 0.25)
        self.assertEqual(volume_gain(-5), 0.0)
        self.assertEqual(volume_gain(150), 1.0)

    def test_scaling_multiplies_every_sample(self) -> None:
        original = wav_of([1000, -2000, 32_000, 0])
        self.assertEqual(list(samples_of(scale_wav(original, 0.5))), [500, -1000, 16_000, 0])
        self.assertEqual(list(samples_of(scale_wav(original, 0.0))), [0, 0, 0, 0])
        self.assertEqual(scale_wav(original, 1.0), original)

    def test_bank_rescales_only_when_the_volume_changes(self) -> None:
        bank = SoundBank(SOUNDS_DIR)
        bank.set_volume(50)
        first = bank.data("paw-tap-1")
        self.assertIs(bank.data("paw-tap-1"), first)
        bank.set_volume(50)
        self.assertIs(bank.data("paw-tap-1"), first)
        bank.set_volume(100)
        self.assertEqual(bank.data("paw-tap-1"), (SOUNDS_DIR / "paw-tap-1.wav").read_bytes())
        bank.set_volume(0)
        self.assertTrue(bank.silent)


class SoundAssetTests(unittest.TestCase):
    def test_every_sound_ships_as_short_mono_16_bit_wav(self) -> None:
        for name in ALL_SOUNDS:
            with self.subTest(name=name):
                with wave.open(str(SOUNDS_DIR / f"{name}.wav"), "rb") as sound:
                    self.assertEqual(sound.getnchannels(), 1)
                    self.assertEqual(sound.getsampwidth(), 2)
                    seconds = sound.getnframes() / sound.getframerate()
                limit = 1.0 if name in MEOW_SOUNDS else 0.2
                self.assertLess(seconds, limit)

    def test_taps_stay_soft_and_never_clip(self) -> None:
        for name in ALL_SOUNDS:
            with self.subTest(name=name):
                peak = max(abs(value) for value in samples_of((SOUNDS_DIR / f"{name}.wav").read_bytes()))
                self.assertLess(peak, 32_767 * 0.55)
                self.assertGreater(peak, 32_767 * 0.2)

    def test_shipped_sounds_match_the_generator(self) -> None:
        # The files are original: they come from scripts/build_sounds.py.
        from scripts.build_sounds import render_all

        rendered = render_all()
        self.assertEqual(set(rendered), set(ALL_SOUNDS))
        for name, data in rendered.items():
            with self.subTest(name=name):
                shipped = samples_of((SOUNDS_DIR / f"{name}.wav").read_bytes())
                fresh = samples_of(data)
                self.assertEqual(len(shipped), len(fresh))
                # Allow one step of rounding for another platform's maths library.
                self.assertLessEqual(max(abs(a - b) for a, b in zip(shipped, fresh)), 1)

    def test_licence_note_ships_with_the_sounds(self) -> None:
        note = (SOUNDS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("CC0", note)
        self.assertIn("build_sounds.py", note)


class PlayerTests(unittest.TestCase):
    def test_queued_player_plays_on_a_worker_and_drops_a_backlog(self) -> None:
        release = threading.Event()
        started = threading.Event()
        played: list[str] = []

        def backend(name: str, data: bytes) -> None:
            played.append(name)
            started.set()
            release.wait(2)

        bank = SoundBank(SOUNDS_DIR)
        player = QueuedSoundPlayer(bank, backend)
        try:
            player.play("paw-tap-1")
            self.assertTrue(started.wait(2))
            player.play("paw-tap-2")  # waits its turn
            player.play("paw-tap-3")  # dropped: one is already waiting
            player.play("paw-tap-4")  # dropped
            release.set()
        finally:
            player.close()
        player._thread.join(2)
        self.assertFalse(player._thread.is_alive())
        self.assertEqual(played[0], "paw-tap-1")
        self.assertNotIn("paw-tap-3", played)
        self.assertNotIn("paw-tap-4", played)

    def test_queued_player_survives_a_failing_device(self) -> None:
        calls: list[str] = []
        done = threading.Event()

        def backend(name: str, data: bytes) -> None:
            calls.append(name)
            if len(calls) == 2:
                done.set()
            raise OSError("no audio device")

        player = QueuedSoundPlayer(SoundBank(SOUNDS_DIR), backend)
        player.play("paw-tap-1")
        for _ in range(100):
            if calls:
                break
            threading.Event().wait(0.01)
        player.play("paw-tap-2")
        self.assertTrue(done.wait(2))
        player.close()

    def test_silent_volume_plays_nothing(self) -> None:
        backend = Mock()
        bank = SoundBank(SOUNDS_DIR)
        bank.set_volume(0)
        player = QueuedSoundPlayer(bank, backend)
        player.play("paw-tap-1")
        player.close()
        player._thread.join(2)
        backend.assert_not_called()

    def test_linux_prefers_pipewire_then_pulse_then_alsa(self) -> None:
        installed = {"paplay": "/usr/bin/paplay", "aplay": "/usr/bin/aplay"}
        self.assertEqual(linux_play_command(installed.get), ("/usr/bin/paplay",))
        self.assertEqual(
            linux_play_command({"aplay": "/usr/bin/aplay"}.get),
            ("/usr/bin/aplay", "-q"),
        )
        self.assertIsNone(linux_play_command(lambda _name: None))

    def test_linux_without_a_player_falls_back_to_silence(self) -> None:
        player = create_sound_player(SOUNDS_DIR, "linux", which=lambda _name: None)
        self.assertIsInstance(player, NullSoundPlayer)

    def test_missing_sound_files_fall_back_to_silence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            player = create_sound_player(Path(directory), sys.platform)
        self.assertIsInstance(player, NullSoundPlayer)

    def test_linux_player_writes_scaled_files_and_runs_the_command(self) -> None:
        from typing_sounds import _CommandBackend

        backend = _CommandBackend(("player-that-does-not-exist",))
        try:
            data = (SOUNDS_DIR / "paw-tap-1.wav").read_bytes()
            with unittest.mock.patch("typing_sounds.subprocess.run") as run:
                backend("paw-tap-1", data)
                backend("paw-tap-1", data)
            path = backend._files.folder / "paw-tap-1.wav"
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args.args[0], ["player-that-does-not-exist", str(path)])
        finally:
            backend.cleanup()
        self.assertFalse(backend._files.folder.exists())

    @unittest.skipUnless(sys.platform == "win32", "winsound is Windows only")
    def test_windows_plays_asynchronously_from_scaled_files(self) -> None:
        import winsound
        from typing_sounds import WindowsSoundPlayer

        self.assertIsInstance(create_sound_player(SOUNDS_DIR, "win32"), WindowsSoundPlayer)
        play_sound = Mock()
        bank = SoundBank(SOUNDS_DIR)
        bank.set_volume(50)
        player = WindowsSoundPlayer(bank, play_sound, clock=lambda: 10.0)
        player.play("paw-tap-1")
        path, flags = play_sound.call_args.args
        self.assertEqual(Path(path).read_bytes(), bank.data("paw-tap-1"))
        self.assertTrue(flags & winsound.SND_ASYNC)
        self.assertTrue(flags & winsound.SND_FILENAME)
        self.assertFalse(flags & winsound.SND_MEMORY)
        player.close()
        play_sound.assert_called_with(None, 0)
        self.assertFalse(Path(path).exists())

    @unittest.skipUnless(sys.platform == "win32", "winsound is Windows only")
    def test_windows_taps_wait_for_a_meow_to_finish(self) -> None:
        from typing_sounds import WindowsSoundPlayer

        now = [10.0]
        play_sound = Mock()
        bank = SoundBank(SOUNDS_DIR)
        player = WindowsSoundPlayer(bank, play_sound, clock=lambda: now[0])
        try:
            player.play("meow-1")
            now[0] += bank.duration("meow-1") - 0.05
            player.play("paw-tap-1")  # would cut the meow off
            now[0] += 0.1
            player.play("paw-tap-2")
            names = [Path(call.args[0]).stem for call in play_sound.call_args_list]
            self.assertEqual(names, ["meow-1", "paw-tap-2"])
        finally:
            player.close()

    @unittest.skipUnless(sys.platform == "win32", "winsound is Windows only")
    def test_windows_survives_a_failing_device(self) -> None:
        from typing_sounds import WindowsSoundPlayer

        play_sound = Mock(side_effect=RuntimeError("Failed to play sound"))
        player = WindowsSoundPlayer(SoundBank(SOUNDS_DIR), play_sound)
        player.play("paw-tap-1")
        player.close()


class TypingSoundsTests(unittest.TestCase):
    def make(self, rng_value: float = 0.99) -> tuple[TypingSounds, Mock, Mock]:
        player = Mock()
        factory = Mock(return_value=player)
        sounds = TypingSounds(factory, SoundChooser(FixedRandom(rng_value)))
        return sounds, factory, player

    def test_off_by_default_and_creates_no_player(self) -> None:
        sounds, factory, _player = self.make()
        sounds.on_key(1.0, "left")
        sounds.preview()
        factory.assert_not_called()
        self.assertFalse(AppSettings().sounds)

    def test_enabled_keys_play_through_one_lazily_made_player(self) -> None:
        sounds, factory, player = self.make()
        sounds.configure(True, 70)
        factory.assert_not_called()
        sounds.on_key(1.0, "left")
        sounds.on_key(2.0, "stomp")
        factory.assert_called_once_with()
        player.set_volume.assert_called_once_with(70)
        self.assertEqual(
            [call.args[0] for call in player.play.call_args_list],
            [PAW_TAP_SOUNDS[0], PAW_STOMP_SOUND],
        )

    def test_volume_changes_reach_an_existing_player(self) -> None:
        sounds, _factory, player = self.make()
        sounds.configure(True, 70)
        sounds.preview()
        sounds.configure(True, 20)
        player.set_volume.assert_called_with(20)

    def test_close_releases_the_player(self) -> None:
        sounds, factory, player = self.make()
        sounds.configure(True, 50)
        sounds.on_key(1.0, "left")
        sounds.close()
        player.close.assert_called_once_with()
        sounds.on_key(5.0, "left")
        self.assertEqual(factory.call_count, 2)


class AppSoundWiringTests(unittest.TestCase):
    def make_app(self, sounds_on: bool, password: bool = False):
        from tests.test_behavior import CatTypeKeyActivityTests

        app = CatTypeKeyActivityTests.make_app()
        app.settings = AppSettings(sounds=sounds_on, sound_volume=40)
        app.tracker.snapshot.return_value.is_password = password
        app.typing_sounds = Mock()
        app.typing_sounds.enabled = sounds_on
        return app

    @staticmethod
    def snapshot(captured_at: float, *, password: bool = False, rect: bool = True):
        from cat_type import CaretSnapshot, ScreenRect

        return CaretSnapshot(
            captured_at,
            ScreenRect(10, 10, 12, 30) if rect else None,
            is_password=password,
        )

    def test_a_key_sound_waits_for_a_fresh_safe_caret(self) -> None:
        app = self.make_app(sounds_on=True)
        app._handle_key_activity(10.0, "stomp")
        # The tracker still describes the caret from before the key.
        app._release_key_sounds(self.snapshot(9.5), now=10.01)
        app.typing_sounds.on_key.assert_not_called()
        app._release_key_sounds(self.snapshot(10.02), now=10.03)
        app.typing_sounds.on_key.assert_called_once_with(10.0, "stomp")

    def test_a_caret_look_from_just_before_the_key_does_not_count(self) -> None:
        app = self.make_app(sounds_on=True)
        app._handle_key_activity(10.0, "left")
        app._release_key_sounds(self.snapshot(9.99), now=10.01)
        app._release_key_sounds(self.snapshot(10.0), now=10.01)
        app.typing_sounds.on_key.assert_not_called()
        app._release_key_sounds(self.snapshot(10.001), now=10.02)
        app.typing_sounds.on_key.assert_called_once_with(10.0, "left")

    def test_keys_are_quiet_when_sounds_are_off(self) -> None:
        app = self.make_app(sounds_on=False)
        app._handle_key_activity(10.0, "left")
        app._release_key_sounds(self.snapshot(10.02), now=10.03)
        app.typing_sounds.on_key.assert_not_called()

    def test_password_fields_stay_silent_even_when_typing_starts_at_once(self) -> None:
        app = self.make_app(sounds_on=True)
        # Before the key the caret looked safe; the fresh look says password.
        app.tracker.snapshot.return_value = self.snapshot(9.9)
        app._handle_key_activity(10.0, "left")
        app._release_key_sounds(self.snapshot(10.02, password=True), now=10.03)
        app._release_key_sounds(self.snapshot(10.2), now=10.2)
        app.typing_sounds.on_key.assert_not_called()

    def test_no_caret_means_no_sound(self) -> None:
        app = self.make_app(sounds_on=True)
        app._handle_key_activity(10.0, "left")
        app._release_key_sounds(self.snapshot(10.02, rect=False), now=10.03)
        app.typing_sounds.on_key.assert_not_called()

    def test_a_key_with_no_fresh_caret_in_time_is_dropped(self) -> None:
        app = self.make_app(sounds_on=True)
        app._handle_key_activity(10.0, "left")
        app._release_key_sounds(self.snapshot(9.0), now=10.3)
        self.assertEqual(len(app._pending_key_sounds), 0)
        app._release_key_sounds(self.snapshot(10.4), now=10.4)
        app.typing_sounds.on_key.assert_not_called()

    def test_pausing_the_cat_drops_queued_sounds(self) -> None:
        app = self.make_app(sounds_on=True)
        app._handle_key_activity(10.0, "left")
        app.settings = AppSettings(enabled=False, sounds=True)
        app._release_key_sounds(self.snapshot(10.02), now=10.03)
        app.typing_sounds.on_key.assert_not_called()
        self.assertEqual(len(app._pending_key_sounds), 0)

    def test_turning_sound_on_or_changing_volume_previews_one_tap(self) -> None:
        app = self.make_app(sounds_on=True)
        app._apply_sound_settings((False, 40))
        app.typing_sounds.configure.assert_called_with(True, 40)
        app.typing_sounds.preview.assert_called_once_with()

        app.typing_sounds.reset_mock()
        app._apply_sound_settings((True, 40))
        app.typing_sounds.preview.assert_not_called()

        app.typing_sounds.reset_mock()
        app._apply_sound_settings((True, 90))
        app.typing_sounds.preview.assert_called_once_with()

    def test_turning_sound_off_is_silent(self) -> None:
        app = self.make_app(sounds_on=False)
        app._apply_sound_settings((True, 40))
        app.typing_sounds.configure.assert_called_with(False, 40)
        app.typing_sounds.preview.assert_not_called()


if __name__ == "__main__":
    unittest.main()
