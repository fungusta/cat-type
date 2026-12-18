from __future__ import annotations

import gc
import queue
import threading
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Callable
from unittest.mock import ANY, Mock, patch

from app_version import APP_VERSION
from auto_update import (
    RELEASE_TAG_URL_PREFIX,
    RELEASES_URL,
    AvailableUpdate,
    InstallerAvailability,
    ReleaseAsset,
    UpdateError,
    UpdateEvent,
    UpdateService,
    UpdateUiState,
)
from cat_type import AppEvent, CatTypeApp, _DaemonUpdateRunner


TERMINAL_EVENT_KINDS = {
    "unavailable",
    "error",
    "cancelled",
    "ready",
}
READY_STATUS = "Cat Type 1.1.0 is ready. Restart to finish updating."


def available_update(version: str = "1.1.0") -> AvailableUpdate:
    return AvailableUpdate(
        version=version,
        tag_name=f"v{version}",
        html_url=f"https://example.test/releases/v{version}",
        package=ReleaseAsset(
            "Cat-Type-Linux-x64.tar.gz",
            "https://example.test/Cat-Type-Linux-x64.tar.gz",
        ),
        sha256="0" * 64,
    )


class ImmediateRunner:
    def __init__(self) -> None:
        self.names: list[str] = []

    def __call__(self, target: object, name: str) -> object:
        self.names.append(name)
        target()
        return target


class DeferredRunner:
    def __init__(self) -> None:
        self.jobs: list[tuple[object, str]] = []

    def __call__(self, target: object, name: str) -> object:
        self.jobs.append((target, name))
        return target


class FakeState:
    install_attempt: str | None = None

    def record_install_attempt(self, version: str) -> None:
        self.install_attempt = version

    def take_install_attempt(self) -> str | None:
        attempt, self.install_attempt = self.install_attempt, None
        return attempt


class FakeService:
    def __init__(
        self,
        result: AvailableUpdate | None = None,
        error: Exception | None = None,
        download_error: Exception | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.download_error = download_error
        self.check_calls: list[tuple[str, str]] = []
        self.downloads: list[AvailableUpdate] = []
        self.on_download: object | None = None
        self.progress_events: list[tuple[int, int]] = []

    def check(self, platform: str, machine: str) -> AvailableUpdate | None:
        self.check_calls.append((platform, machine))
        if self.error is not None:
            raise self.error
        return self.result

    def download_verified(self, update: AvailableUpdate, progress=None) -> Path:
        self.downloads.append(update)
        if progress is not None:
            progress(50, 100)
            self.progress_events.append((50, 100))
            progress(100, 100)
            self.progress_events.append((100, 100))
        if self.download_error is not None:
            raise self.download_error
        if self.on_download is not None:
            self.on_download()
        return Path("/cache") / update.package.name


class FakeInstaller:
    def __init__(
        self,
        availability: InstallerAvailability | None = None,
    ) -> None:
        self._availability = availability or InstallerAvailability(
            True,
            "Automatic updates are ready.",
        )
        self.prepared: list[tuple[Path, AvailableUpdate]] = []
        self.started: list[object] = []
        self.discarded: list[object] = []
        self.start_error: Exception | None = None

    def availability(self) -> InstallerAvailability:
        return self._availability

    def prepare(self, package: Path, update: AvailableUpdate) -> object:
        prepared = (package, update.version)
        self.prepared.append((package, update))
        return prepared

    def start(self, prepared: object) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.started.append(prepared)

    def discard(self, prepared: object) -> None:
        self.discarded.append(prepared)


class BlockingInstaller(FakeInstaller):
    def __init__(self, blocking_stage: str) -> None:
        super().__init__()
        self.blocking_stage = blocking_stage
        self.handoff_entered = threading.Event()
        self.release_handoff = threading.Event()

    def prepare(self, package: Path, update: AvailableUpdate) -> object:
        if self.blocking_stage == "prepare":
            self.handoff_entered.set()
            if not self.release_handoff.wait(timeout=1.0):
                raise RuntimeError("prepare test barrier timed out")
        return super().prepare(package, update)

    def start(self, prepared: object) -> None:
        if self.blocking_stage == "start":
            self.handoff_entered.set()
            if not self.release_handoff.wait(timeout=1.0):
                raise RuntimeError("start test barrier timed out")
        super().start(prepared)


def setUpModule() -> None:
    # Earlier UI tests leave Tk roots in reference cycles. If the cycle
    # collector first runs on one of this module's worker threads, Tcl
    # deletes the interpreter from the wrong thread ("Tcl_AsyncDelete") and
    # can stall the thread under test. Collect them on the main thread first.
    gc.collect()


class UpdateControllerTests(unittest.TestCase):
    def make_app(
        self,
        *,
        service: FakeService | None = None,
        state: FakeState | None = None,
        installer: FakeInstaller | None = None,
        runner: object | None = None,
        before_handoff: Callable[[str], None] | None = None,
        platform_name: str = "linux",
        frozen: bool = True,
    ) -> CatTypeApp:
        app = CatTypeApp.__new__(CatTypeApp)
        app._shutting_down = False
        app._settings_window = None
        app._update_status = "Ready to check for updates."
        app._initialize_update_controller(
            update_service=service or FakeService(),
            update_state=state or FakeState(),
            update_installer=installer or FakeInstaller(),
            thread_runner=runner or ImmediateRunner(),
            platform_name=platform_name,
            machine="x86_64",
            frozen=frozen,
            before_handoff=before_handoff,
        )
        app._hide = Mock()
        app._tray_icon = None
        app.keyboard = Mock()
        app.tracker = Mock()
        app.root = Mock()
        return app

    def available_app(self, **kwargs: object) -> CatTypeApp:
        kwargs.setdefault("service", FakeService(result=available_update()))
        app = self.make_app(**kwargs)  # type: ignore[arg-type]
        app.check_for_updates()
        app._drain_update_events()
        self.assertEqual(app.update_ui_state.phase, "available")
        return app

    def ready_app(self, **kwargs: object) -> CatTypeApp:
        app = self.available_app(**kwargs)
        with patch("cat_type.post_notice", return_value=True):
            app.download_update()
            app._drain_update_events()
        self.assertEqual(app.update_ui_state.phase, "ready")
        return app

    def test_update_events_and_installer_status_are_immutable(self) -> None:
        event = UpdateEvent(1, "stage", message="Checking")
        availability = InstallerAvailability(False, "Manual update required.")
        ui_state = UpdateUiState("idle", "Ready")

        with self.assertRaises(FrozenInstanceError):
            event.message = "changed"  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            availability.can_install = True  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            ui_state.phase = "ready"  # type: ignore[misc]

    def test_check_runs_every_time_on_packaged_platforms(self) -> None:
        for platform_name in ("linux", "win32", "darwin"):
            with self.subTest(platform=platform_name):
                service = FakeService()
                app = self.make_app(service=service, platform_name=platform_name)

                app.check_for_updates()
                app._drain_update_events()
                app.check_for_updates()
                app._drain_update_events()

                self.assertEqual(len(service.check_calls), 2)

    def test_concurrent_check_requests_collapse(self) -> None:
        service = FakeService()
        runner = DeferredRunner()
        app = self.make_app(service=service, runner=runner)

        app.check_for_updates()
        app.check_for_updates()

        self.assertEqual(len(runner.jobs), 1)
        target, _name = runner.jobs.pop()
        target()  # type: ignore[operator]
        self.assertEqual(service.check_calls, [("linux", "x86_64")])

    def test_check_pressed_during_a_failing_check_runs_again(self) -> None:
        service = FakeService(error=UpdateError("network unavailable"))
        runner = DeferredRunner()
        app = self.make_app(service=service, runner=runner)

        app.check_for_updates()
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        service.error = None
        app._drain_update_events()

        self.assertEqual(len(runner.jobs), 1)
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        self.assertEqual(len(service.check_calls), 2)
        self.assertEqual(
            app.update_ui_state, UpdateUiState("idle", "Cat Type is up to date.")
        )

    def test_worker_results_change_settings_only_when_tk_drains_events(self) -> None:
        settings = Mock()
        settings.window.winfo_exists.return_value = True
        app = self.make_app(service=FakeService())
        app._settings_window = settings

        app.check_for_updates()

        settings.set_update_state.assert_called_once_with(
            UpdateUiState("checking", "Checking for updates…")
        )
        settings.set_update_state.reset_mock()
        app._drain_update_events()

        settings.set_update_state.assert_called_with(
            UpdateUiState("idle", "Cat Type is up to date.")
        )

    def test_state_changes_refresh_the_tray_menu(self) -> None:
        app = self.make_app(service=FakeService(result=available_update()))
        app._tray_icon = Mock()

        app.check_for_updates()
        app._drain_update_events()

        self.assertGreaterEqual(app._tray_icon.update_menu.call_count, 2)

    def test_up_to_date_check_says_so(self) -> None:
        app = self.make_app()

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(
            app.update_ui_state, UpdateUiState("idle", "Cat Type is up to date.")
        )

    def test_failed_check_reports_error(self) -> None:
        app = self.make_app(
            service=FakeService(error=UpdateError("network unavailable")),
        )

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(app.update_ui_state.phase, "idle")
        self.assertEqual(
            app.update_ui_state.status, "Update failed: network unavailable"
        )

    def test_check_finding_update_opens_nothing_and_offers_update(
        self,
    ) -> None:
        service = FakeService(result=available_update())
        app = self.make_app(service=service)

        with patch("cat_type.messagebox") as box:
            app.check_for_updates()
            app._drain_update_events()

        self.assertEqual(
            app.update_ui_state,
            UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"),
        )
        self.assertEqual(service.downloads, [])
        self.assertEqual(box.method_calls, [])
        self.assertIsNone(app._active_update_operation_id)

    def test_stale_generation_event_cannot_overwrite_active_operation(self) -> None:
        runner = DeferredRunner()
        app = self.make_app(runner=runner)

        app.check_for_updates()
        active_operation = app._active_update_operation_id
        assert active_operation is not None
        app.update_events.put(
            UpdateEvent(active_operation - 1, "stage", message="stale status")
        )

        app._drain_update_events()

        self.assertEqual(app._update_status, "Checking for updates…")
        self.assertTrue(app._update_worker_active)

    def test_source_checkout_never_checks_or_downloads(self) -> None:
        status = "Source checkouts cannot update themselves."
        service = FakeService(result=available_update())
        app = self.make_app(
            service=service,
            installer=FakeInstaller(InstallerAvailability(False, status)),
            frozen=False,
        )

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(service.check_calls, [])
        self.assertEqual(service.downloads, [])
        self.assertEqual(app.update_ui_state, UpdateUiState("idle", status))

    def test_protected_packaged_install_reports_update_without_offering_it(
        self,
    ) -> None:
        service = FakeService(result=available_update())
        state = FakeState()
        app = self.make_app(
            service=service,
            state=state,
            installer=FakeInstaller(
                InstallerAvailability(False, "This Linux location is protected.")
            ),
        )

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(service.check_calls, [("linux", "x86_64")])
        self.assertEqual(service.downloads, [])
        self.assertEqual(app.update_ui_state.phase, "idle")
        self.assertEqual(
            app.update_ui_state.status,
            "Cat Type 1.1.0 is available. This Linux location is protected.",
        )

    def test_check_while_available_moves_to_newer_version(self) -> None:
        service = FakeService(result=available_update())
        app = self.available_app(service=service)
        service.result = available_update("1.2.0")

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(
            app.update_ui_state,
            UpdateUiState("available", "Cat Type 1.2.0 is available.", "1.2.0"),
        )

    def test_quiet_check_while_available_keeps_the_offer_on_error(self) -> None:
        service = FakeService(result=available_update())
        app = self.available_app(service=service)
        service.result = None
        service.error = UpdateError("offline")

        app.check_for_updates()
        app._drain_update_events()

        self.assertEqual(
            app.update_ui_state,
            UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"),
        )

    def test_download_supersedes_a_quiet_check_in_flight(self) -> None:
        service = FakeService(result=available_update())
        runner = DeferredRunner()
        app = self.make_app(service=service, runner=runner)
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.check_for_updates()  # quiet check, still queued

        app.download_update()

        self.assertEqual(app.update_ui_state.phase, "downloading")
        self.assertEqual(len(runner.jobs), 2)


class UpdateFlowTests(unittest.TestCase):
    make_app = UpdateControllerTests.make_app
    available_app = UpdateControllerTests.available_app
    ready_app = UpdateControllerTests.ready_app

    def test_download_update_prepares_and_waits_for_restart(self) -> None:
        service = FakeService(result=available_update())
        installer = FakeInstaller()
        app = self.available_app(service=service, installer=installer)
        app.shutdown = Mock()

        with patch("cat_type.post_notice", return_value=True):
            app.download_update()
            app._drain_update_events()

        self.assertEqual(service.downloads, [available_update()])
        self.assertEqual(
            installer.prepared,
            [(Path("/cache") / "Cat-Type-Linux-x64.tar.gz", available_update())],
        )
        self.assertEqual(installer.started, [])
        self.assertEqual(
            app.update_ui_state, UpdateUiState("ready", READY_STATUS, "1.1.0")
        )
        self.assertIsNone(app._active_update_operation_id)
        app.shutdown.assert_not_called()

    def test_download_statuses_follow_real_boundaries(self) -> None:
        settings = Mock()
        settings.window.winfo_exists.return_value = True
        app = self.available_app()
        app._settings_window = settings

        with patch("cat_type.post_notice", return_value=True):
            app.download_update()
            app._drain_update_events()

        statuses = [call.args[0].status for call in settings.set_update_state.call_args_list]
        self.assertEqual(
            statuses,
            [
                "Downloading update…",
                "Downloading update… 50%",
                "Verifying Cat Type 1.1.0…",
                "Preparing Cat Type 1.1.0…",
                READY_STATUS,
            ],
        )

    def test_progress_without_total_shows_no_percent(self) -> None:
        runner = DeferredRunner()
        app = self.make_app(service=FakeService(result=available_update()), runner=runner)
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.download_update()
        operation_id = app._active_update_operation_id
        assert operation_id is not None

        app._handle_update_event(
            UpdateEvent(operation_id, "progress", received=10, total=0)
        )

        self.assertEqual(app.update_ui_state.phase, "downloading")
        self.assertEqual(app.update_ui_state.status, "Downloading update…")

    def test_download_progress_redraws_only_when_something_visible_changes(
        self,
    ) -> None:
        runner = DeferredRunner()
        app = self.make_app(service=FakeService(result=available_update()), runner=runner)
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.download_update()
        operation_id = app._active_update_operation_id
        assert operation_id is not None
        tray = Mock()
        settings = Mock()
        settings.window.winfo_exists.return_value = True
        app._tray_icon = tray
        app._settings_window = settings

        for received in (1, 2, 3, 500, 501, 1000):
            app._handle_update_event(
                UpdateEvent(operation_id, "progress", received=received, total=1000)
            )

        shown = [call.args[0].status for call in settings.set_update_state.call_args_list]
        self.assertEqual(
            shown,
            [
                "Downloading update… 0%",
                "Downloading update… 50%",
                "Downloading update… 100%",
            ],
        )
        tray.update_menu.assert_not_called()

    def test_download_error_offers_retry(self) -> None:
        installer = FakeInstaller()
        app = self.available_app(
            service=FakeService(
                result=available_update(), download_error=UpdateError("boom")
            ),
            installer=installer,
        )

        app.download_update()
        app._drain_update_events()

        self.assertEqual(
            app.update_ui_state,
            UpdateUiState("available", "Update failed: boom", "1.1.0"),
        )
        self.assertEqual(installer.prepared, [])
        self.assertIsNone(app._active_update_operation_id)

    def test_prepare_error_offers_retry(self) -> None:
        class FailingPrepare(FakeInstaller):
            def prepare(self, package: Path, update: AvailableUpdate) -> object:
                raise RuntimeError("The disk image could not be opened.")

        app = self.available_app(installer=FailingPrepare())

        app.download_update()
        app._drain_update_events()

        self.assertEqual(app.update_ui_state.phase, "available")
        self.assertEqual(
            app.update_ui_state.status,
            "Update failed: The disk image could not be opened.",
        )

    def test_download_update_does_nothing_unless_an_update_is_offered(self) -> None:
        service = FakeService()
        app = self.make_app(service=service)

        app.download_update()

        self.assertEqual(service.downloads, [])
        self.assertEqual(app.update_ui_state.phase, "idle")

    def test_restart_to_update_starts_installer_records_attempt_and_shuts_down(
        self,
    ) -> None:
        installer = FakeInstaller()
        state = FakeState()
        sequence: list[str] = []
        app = self.ready_app(installer=installer, state=state)
        app.shutdown = Mock(side_effect=lambda: sequence.append("shutdown"))
        original_start = installer.start
        installer.start = lambda prepared: (  # type: ignore[method-assign]
            original_start(prepared),
            sequence.append("started"),
        )[-1]

        app.restart_to_update()

        prepared = (Path("/cache") / "Cat-Type-Linux-x64.tar.gz", "1.1.0")
        self.assertEqual(installer.started, [prepared])
        self.assertEqual(state.install_attempt, "1.1.0")
        self.assertEqual(sequence, ["started", "shutdown"])
        self.assertEqual(installer.discarded, [])

    def test_restart_failure_discards_and_offers_retry(self) -> None:
        installer = FakeInstaller()
        app = self.ready_app(installer=installer)
        installer.start_error = RuntimeError("An update is already in progress.")
        app.shutdown = Mock()

        app.restart_to_update()

        self.assertEqual(len(installer.discarded), 1)
        self.assertEqual(
            app.update_ui_state,
            UpdateUiState(
                "available",
                "Update failed: An update is already in progress.",
                "1.1.0",
            ),
        )
        app.shutdown.assert_not_called()

    def test_os_errors_reach_the_user_without_raw_errno_text(self) -> None:
        installer = FakeInstaller()
        app = self.ready_app(installer=installer)
        installer.start_error = PermissionError(
            13, "Permission denied", "/Applications/Cat Type.app"
        )
        app.shutdown = Mock()

        app.restart_to_update()

        status = app.update_ui_state.status
        self.assertNotIn("Errno", status)
        self.assertNotIn("/Applications", status)
        self.assertIn("Permission denied", status)

    def test_ready_posts_one_notification(self) -> None:
        app = self.available_app()

        with patch("cat_type.post_notice", return_value=True) as notice:
            app.download_update()
            app._drain_update_events()

        notice.assert_called_once_with(
            "Cat Type update ready",
            "Cat Type 1.1.0 is ready — restart to update.",
            "update-ready",
            ANY,
        )

    def test_shutdown_while_ready_discards_prepared_update(self) -> None:
        installer = FakeInstaller()
        app = self.ready_app(installer=installer)

        app.shutdown()

        self.assertEqual(len(installer.discarded), 1)
        self.assertEqual(installer.started, [])

    def test_ready_event_drained_after_shutdown_is_discarded(self) -> None:
        installer = FakeInstaller()
        app = self.available_app(installer=installer)
        app.download_update()  # ImmediateRunner: the ready event is queued

        app.shutdown()
        app._drain_update_events()

        self.assertEqual(len(installer.discarded), 1)
        self.assertEqual(installer.started, [])

    def test_shutdown_during_download_prevents_prepare(self) -> None:
        service = FakeService(result=available_update())
        installer = FakeInstaller()
        app = self.available_app(service=service, installer=installer)
        service.on_download = app.shutdown

        app.download_update()
        app._drain_update_events()

        self.assertEqual(installer.prepared, [])
        self.assertEqual(installer.started, [])
        self.assertFalse(app._update_worker_active)

    def test_shutdown_winning_prepare_handoff_prevents_prepare(self) -> None:
        installer = FakeInstaller()
        app_ref: list[CatTypeApp] = []

        def before_handoff(stage: str) -> None:
            shutdown = threading.Thread(target=app_ref[0].shutdown)
            shutdown.start()
            shutdown.join(timeout=1.0)
            self.assertFalse(shutdown.is_alive())

        app = self.available_app(installer=installer, before_handoff=before_handoff)
        app_ref.append(app)

        app.download_update()
        app._drain_update_events()

        self.assertEqual(installer.prepared, [])
        self.assertFalse(app._update_worker_active)

    def test_shutdown_during_prepare_returns_promptly_and_discards_it(self) -> None:
        installer = BlockingInstaller("prepare")
        runner = DeferredRunner()
        app = self.make_app(
            service=FakeService(result=available_update()),
            installer=installer,
            runner=runner,
        )
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.download_update()
        install_thread = threading.Thread(target=runner.jobs.pop()[0])  # type: ignore[arg-type]
        try:
            install_thread.start()
            self.assertTrue(installer.handoff_entered.wait(timeout=1.0))
            shutdown_thread = threading.Thread(target=app.shutdown)
            shutdown_thread.start()
            shutdown_thread.join(timeout=0.5)
            self.assertFalse(shutdown_thread.is_alive(), "shutdown waited on prepare")
        finally:
            installer.release_handoff.set()
            install_thread.join(timeout=1.0)
        app._drain_update_events()
        self.assertEqual(installer.started, [])
        self.assertEqual(len(installer.discarded), 1)

    def test_event_drain_is_not_blocked_while_prepare_runs(self) -> None:
        installer = BlockingInstaller("prepare")
        runner = DeferredRunner()
        app = self.make_app(
            service=FakeService(result=available_update()),
            installer=installer,
            runner=runner,
        )
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.download_update()
        install_thread = threading.Thread(target=runner.jobs.pop()[0])  # type: ignore[arg-type]
        try:
            install_thread.start()
            self.assertTrue(installer.handoff_entered.wait(timeout=1.0))
            drain = threading.Thread(target=app._drain_update_events)
            drain.start()
            drain.join(timeout=0.5)
            self.assertFalse(drain.is_alive(), "Tk event drain blocked on prepare")
        finally:
            installer.release_handoff.set()
            install_thread.join(timeout=1.0)

    def test_check_is_skipped_while_downloading_or_ready(self) -> None:
        service = FakeService(result=available_update())
        runner = DeferredRunner()
        app = self.make_app(service=service, runner=runner)
        app.check_for_updates()
        runner.jobs.pop()[0]()  # type: ignore[operator]
        app._drain_update_events()
        app.download_update()
        downloading = app.update_ui_state

        app.check_for_updates()
        app.check_for_updates()

        self.assertEqual(app.update_ui_state, downloading)
        self.assertEqual(len(runner.jobs), 1)
        with patch("cat_type.post_notice", return_value=True):
            runner.jobs.pop()[0]()  # type: ignore[operator]
            app._drain_update_events()
        ready = app.update_ui_state
        self.assertEqual(ready.phase, "ready")

        app.check_for_updates()
        app.check_for_updates()

        self.assertEqual(app.update_ui_state, ready)
        self.assertEqual(runner.jobs, [])
        self.assertEqual(len(service.check_calls), 1)

    def test_primary_update_action_dispatches_by_phase(self) -> None:
        app = self.make_app()
        expected = {
            "idle": "check_for_updates",
            "available": "download_update",
            "ready": "restart_to_update",
            "checking": None,
            "downloading": None,
        }
        for phase, action in expected.items():
            with self.subTest(phase=phase):
                app.check_for_updates = Mock()
                app.download_update = Mock()
                app.restart_to_update = Mock()
                app.update_ui_state = UpdateUiState(phase, "", "1.1.0")  # type: ignore[arg-type]

                app.primary_update_action()

                for name in ("check_for_updates", "download_update", "restart_to_update"):
                    mock = getattr(app, name)
                    if name == action:
                        if name == "check_for_updates":
                            mock.assert_called_once_with()
                        else:
                            mock.assert_called_once_with()
                    else:
                        mock.assert_not_called()


class TrayUpdateItemTests(unittest.TestCase):
    make_app = UpdateControllerTests.make_app

    def test_tray_update_item_follows_phase(self) -> None:
        app = self.make_app()
        expected = {
            "idle": (True, "Check for Updates"),
            "checking": (False, "Checking for Updates…"),
            "available": (True, "Update to Cat Type 1.1.0"),
            "downloading": (False, "Downloading Update…"),
            "ready": (True, "Restart to Update"),
        }
        for phase, (enabled, label) in expected.items():
            with self.subTest(phase=phase):
                app.update_ui_state = UpdateUiState(phase, "", "1.1.0")  # type: ignore[arg-type]

                self.assertEqual(app._update_menu_enabled(None), enabled)
                self.assertEqual(app._update_menu_label(None), label)

    def test_update_action_event_runs_primary_update_action(self) -> None:
        app = self.make_app()
        app._shutdown_signal = None
        app.primary_update_action = Mock()
        app.shutdown = Mock()
        app.events = queue.SimpleQueue()
        app.events.put(AppEvent("update-action", 0.0))
        app.events.put(AppEvent("quit", 0.0))

        app._tick()

        app.primary_update_action.assert_called_once_with()
        app.shutdown.assert_called_once_with()


class TrayCheckNoticeTests(unittest.TestCase):
    """A check started from the tray says how it went in a notification."""

    make_app = UpdateControllerTests.make_app

    def choose_tray_item(self, app: CatTypeApp) -> list[tuple[str, str]]:
        app._shutdown_signal = None
        app.shutdown = Mock()
        app.events = queue.SimpleQueue()
        app.events.put(AppEvent("update-action", 0.0))
        app.events.put(AppEvent("quit", 0.0))
        with patch("cat_type.post_notice", return_value=True) as notice:
            app._tick()
            app._drain_update_events()
        return [(call.args[0], call.args[1]) for call in notice.call_args_list]

    def test_tray_check_says_when_cat_type_is_up_to_date(self) -> None:
        notices = self.choose_tray_item(self.make_app(service=FakeService()))

        self.assertEqual(len(notices), 1)
        title, body = notices[0]
        self.assertEqual(title, "Cat Type is up to date")
        self.assertIn(APP_VERSION, body)

    def test_tray_check_says_when_an_update_is_available(self) -> None:
        app = self.make_app(service=FakeService(result=available_update()))

        notices = self.choose_tray_item(app)

        self.assertEqual(len(notices), 1)
        title, body = notices[0]
        self.assertEqual(title, "Cat Type update available")
        self.assertIn("Update to Cat Type 1.1.0", body)
        self.assertEqual(app.update_ui_state.phase, "available")

    def test_tray_check_says_when_the_check_failed(self) -> None:
        app = self.make_app(
            service=FakeService(error=UpdateError("network unavailable"))
        )

        notices = self.choose_tray_item(app)

        self.assertEqual(len(notices), 1)
        title, body = notices[0]
        self.assertEqual(title, "Couldn't check for updates")
        self.assertIn("network unavailable", body.lower())

    def test_settings_check_posts_no_notice(self) -> None:
        app = self.make_app(service=FakeService(result=available_update()))

        with patch("cat_type.post_notice", return_value=True) as notice:
            app.primary_update_action()
            app._drain_update_events()

        notice.assert_not_called()


class ProductionUpdateRunnerTests(unittest.TestCase):
    def test_all_operations_reuse_one_daemon_worker_thread(self) -> None:
        runner = _DaemonUpdateRunner()
        identities: queue.SimpleQueue[int] = queue.SimpleQueue()
        first_done = threading.Event()
        second_done = threading.Event()

        def operation(done: threading.Event) -> None:
            identities.put(threading.get_ident())
            done.set()

        first_worker = runner(lambda: operation(first_done), "first-update")
        self.assertTrue(first_done.wait(timeout=1.0))
        second_worker = runner(lambda: operation(second_done), "second-update")
        self.assertTrue(second_done.wait(timeout=1.0))

        self.assertIs(first_worker, second_worker)
        self.assertTrue(first_worker.daemon)
        self.assertEqual(identities.get(), identities.get())

    def test_escaping_base_exception_does_not_strand_later_job(self) -> None:
        runner = _DaemonUpdateRunner()
        first_started = threading.Event()
        second_done = threading.Event()

        def broken_job() -> None:
            first_started.set()
            raise SystemExit("broken update job")

        runner(broken_job, "broken-update")
        self.assertTrue(first_started.wait(timeout=1.0))
        runner(second_done.set, "later-update")

        self.assertTrue(second_done.wait(timeout=1.0))


class SimulatedTkRoot:
    """A Tk root whose ``mainloop`` plays scheduled callbacks on a fake clock."""

    def __init__(self, run_for_ms: int) -> None:
        self.run_for_ms = run_for_ms
        self.now_ms = 0
        self._scheduled: list[tuple[int, int, Callable[[], object]]] = []
        self._order = 0

    def after(self, delay_ms: int, callback: Callable[[], object]) -> str:
        self._order += 1
        self._scheduled.append((self.now_ms + delay_ms, self._order, callback))
        return f"after#{self._order}"

    def after_cancel(self, _identifier: str) -> None:
        pass

    def mainloop(self) -> None:
        while self._scheduled:
            self._scheduled.sort(key=lambda entry: entry[:2])
            due_ms, _order, callback = self._scheduled[0]
            if due_ms > self.run_for_ms:
                break
            self._scheduled.pop(0)
            self.now_ms = due_ms
            callback()
        self.now_ms = self.run_for_ms


class RecordingOpener:
    """Stands in for the HTTPS opener; every call would be a network request."""

    def __init__(self, latest_version: str | None = None) -> None:
        self.latest_version = latest_version
        self.requests: list[object] = []

    def __call__(self, request: object, *, timeout: float) -> object:
        self.requests.append(request)
        if self.latest_version is None:
            raise OSError("no network in tests")
        return FakeResponse(request, self.latest_version)


class FakeResponse:
    def __init__(self, request: object, version: str) -> None:
        url = request.full_url  # type: ignore[attr-defined]
        if url == RELEASES_URL:
            self._url = RELEASE_TAG_URL_PREFIX + f"v{version}"
            self._body = b""
        else:
            self._url = url
            self._body = (
                "a" * 64 + "  Cat-Type-Linux-x64.tar.gz\n"
            ).encode("ascii")
        self.headers: dict[str, str] = {}

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def geturl(self) -> str:
        return self._url

    def read(self, size: int = -1) -> bytes:
        chunk, self._body = self._body, b""
        return chunk


class UpdateChecksOnlyOnRequestTests(unittest.TestCase):
    make_app = UpdateControllerTests.make_app

    TWO_DAYS_MS = 48 * 60 * 60 * 1000

    def launched_app(
        self, platform_name: str, opener: RecordingOpener
    ) -> CatTypeApp:
        app = self.make_app(
            service=UpdateService(current_version="1.0.0", opener=opener),
            platform_name=platform_name,
        )
        app.root = SimulatedTkRoot(run_for_ms=self.TWO_DAYS_MS)
        app._start_tray = Mock()
        app._ensure_activity_monitoring = Mock()
        app.animation = Mock()
        app._first_run = False
        app._requires_input_monitoring = False
        app._input_monitoring_missing = Mock(return_value=False)
        app._tick = Mock()
        app._flush_usage_periodically = Mock()
        return app

    def test_running_for_two_days_makes_no_update_request(self) -> None:
        for platform_name in ("darwin", "win32", "linux"):
            with self.subTest(platform=platform_name):
                opener = RecordingOpener()
                app = self.launched_app(platform_name, opener)

                app.run()
                app._drain_update_events()

                self.assertEqual(opener.requests, [])
                self.assertEqual(
                    app.update_ui_state,
                    UpdateUiState("idle", "Ready to check for updates."),
                )

    def test_check_for_updates_action_offers_a_newer_release(self) -> None:
        opener = RecordingOpener(latest_version="1.1.0")
        app = self.launched_app("linux", opener)
        app.run()
        self.assertEqual(opener.requests, [])

        app.primary_update_action()
        app._drain_update_events()

        self.assertEqual(
            app.update_ui_state,
            UpdateUiState("available", "Cat Type 1.1.0 is available.", "1.1.0"),
        )
        self.assertEqual(app._update_menu_label(None), "Update to Cat Type 1.1.0")
        self.assertGreaterEqual(len(opener.requests), 1)


class InstallReportTests(unittest.TestCase):
    make_app = UpdateControllerTests.make_app

    def test_failed_install_is_reported_on_next_launch(self) -> None:
        state = FakeState()
        state.install_attempt = "99.0.0"
        app = self.make_app(state=state)

        with patch("cat_type.post_notice", return_value=True) as notice:
            app._report_failed_update_install()

        self.assertIn("99.0.0", app._update_status)
        self.assertIn(RELEASES_URL, app._update_status)
        self.assertEqual(app.update_ui_state.phase, "idle")
        notice.assert_called_once()
        self.assertIsNone(state.install_attempt)

    def test_successful_install_is_not_reported(self) -> None:
        state = FakeState()
        state.install_attempt = APP_VERSION
        app = self.make_app(state=state)
        before = app.update_ui_state

        with patch("cat_type.post_notice", return_value=True) as notice:
            app._report_failed_update_install()

        self.assertEqual(app.update_ui_state, before)
        notice.assert_not_called()
        self.assertIsNone(state.install_attempt)


if __name__ == "__main__":
    unittest.main()
