from __future__ import annotations

import gc
import hashlib
import io
import json
import os
import ssl
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.request import Request

import auto_update
from auto_update import (
    RELEASE_DOWNLOAD_URL_PREFIX,
    RELEASE_TAG_URL_PREFIX,
    RELEASES_URL,
    AvailableUpdate,
    ReleaseAsset,
    UpdateError,
    UpdateService,
    UpdateStateStore,
    is_newer_version,
)
from cat_settings import default_settings_path


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        *,
        content_length: int | None = None,
        url: str = "https://github.com/fungusta/cat-type/releases/tag/v1.1.0",
    ) -> None:
        self._stream = io.BytesIO(body)
        self.headers = (
            {} if content_length is None else {"Content-Length": str(content_length)}
        )
        self.url = url

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class ChunkedResponse(FakeResponse):
    def __init__(
        self,
        body: bytes,
        *,
        chunk_size: int,
        content_length: int | None = None,
        fail_after_reads: int | None = None,
        url: str = "https://objects.githubusercontent.com/final",
    ) -> None:
        super().__init__(body, content_length=content_length, url=url)
        self.chunk_size = chunk_size
        self.fail_after_reads = fail_after_reads
        self.read_count = 0

    def read(self, size: int = -1) -> bytes:
        if self.fail_after_reads is not None and self.read_count >= self.fail_after_reads:
            raise OSError("connection interrupted")
        self.read_count += 1
        bounded_size = self.chunk_size if size < 0 else min(size, self.chunk_size)
        return self._stream.read(bounded_size)


class FakeOpener:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[Request, float]] = []

    def __call__(self, request: Request, *, timeout: float) -> FakeResponse:
        self.calls.append((request, timeout))
        if not self.responses:
            raise AssertionError("unexpected HTTP request")
        return self.responses.pop(0)


def setUpModule() -> None:
    # Earlier UI tests leave Tk roots in reference cycles. If the cycle
    # collector first runs on one of this module's worker threads, Tcl
    # deletes the interpreter from the wrong thread ("Tcl_AsyncDelete") and
    # can stall the thread under test. Collect them on the main thread first.
    gc.collect()


TAG = RELEASE_TAG_URL_PREFIX
DOWNLOAD = RELEASE_DOWNLOAD_URL_PREFIX
PACKAGE_NAMES = (
    "Cat-Type-Windows-x64.exe",
    "Cat-Type-macOS-x64.dmg",
    "Cat-Type-macOS-arm64.dmg",
    "Cat-Type-Linux-x64.tar.gz",
    "Cat-Type-Linux-arm64.tar.gz",
)


def digest_for(name: str) -> str:
    return hashlib.sha256(name.encode("ascii")).hexdigest()


def checksums_for(*names: str) -> bytes:
    return "".join(f"{digest_for(name)}  {name}\n" for name in names).encode("ascii")


def service_for_release(
    tag: str = "v1.1.0",
    *,
    checksums: bytes | None = None,
    current_version: str = "1.0.5",
    final_url: str | None = None,
) -> tuple[UpdateService, FakeOpener]:
    sums = checksums_for(*PACKAGE_NAMES) if checksums is None else checksums
    opener = FakeOpener(
        [
            FakeResponse(b"", url=final_url or TAG + tag),
            FakeResponse(
                sums,
                content_length=len(sums),
                url="https://release-assets.githubusercontent.com/sums",
            ),
        ]
    )
    return UpdateService(current_version=current_version, opener=opener), opener


class ReleaseDiscoveryTests(unittest.TestCase):
    def test_check_reads_version_from_latest_release_redirect(self) -> None:
        service, opener = service_for_release()

        update = service.check("win32", "AMD64")

        self.assertEqual(
            update,
            AvailableUpdate(
                version="1.1.0",
                tag_name="v1.1.0",
                html_url=TAG + "v1.1.0",
                package=ReleaseAsset(
                    name="Cat-Type-Windows-x64.exe",
                    url=DOWNLOAD + "v1.1.0/Cat-Type-Windows-x64.exe",
                ),
                sha256=digest_for("Cat-Type-Windows-x64.exe"),
            ),
        )
        (head, head_timeout), (sums, _) = opener.calls
        headers = {key.lower(): value for key, value in head.header_items()}
        self.assertEqual(head.get_method(), "HEAD")
        self.assertEqual(head.full_url, RELEASES_URL)
        self.assertEqual(headers["user-agent"], "Cat-Type/1.0.5")
        self.assertEqual(head_timeout, 10)
        self.assertEqual(sums.full_url, DOWNLOAD + "v1.1.0/SHA256SUMS.txt")
        self.assertFalse(
            any("api.github.com" in request.full_url for request, _ in opener.calls)
        )

    def test_selects_the_package_for_each_platform(self) -> None:
        for platform, machine, expected in (
            ("linux", "x86_64", "Cat-Type-Linux-x64.tar.gz"),
            ("linux", "aarch64", "Cat-Type-Linux-arm64.tar.gz"),
            ("darwin", "x86_64", "Cat-Type-macOS-x64.dmg"),
            ("darwin", "arm64", "Cat-Type-macOS-arm64.dmg"),
            ("darwin", "aarch64", "Cat-Type-macOS-arm64.dmg"),
        ):
            with self.subTest(platform=platform, machine=machine):
                service, _ = service_for_release()

                update = service.check(platform, machine)

                assert update is not None
                self.assertEqual(update.package.name, expected)
                self.assertEqual(update.package.url, DOWNLOAD + "v1.1.0/" + expected)
                self.assertEqual(update.sha256, digest_for(expected))

    def test_check_returns_none_without_fetching_checksums_when_not_newer(
        self,
    ) -> None:
        for tag in ("v1.0.5", "v1.0.4", "v0.99.99"):
            with self.subTest(tag=tag):
                service, opener = service_for_release(tag)

                self.assertIsNone(service.check("linux", "x86_64"))
                self.assertEqual(len(opener.calls), 1)

    def test_check_returns_none_when_checksums_do_not_list_this_platform(
        self,
    ) -> None:
        service, _ = service_for_release(
            checksums=checksums_for("Cat-Type-Linux-x64.tar.gz")
        )

        self.assertIsNone(service.check("win32", "AMD64"))

    def test_check_rejects_redirect_outside_release_tags(self) -> None:
        for final in (
            "https://github.com/fungusta/cat-type/releases",
            "https://github.com/someone/else/releases/tag/v9.0.0",
            "http://github.com/fungusta/cat-type/releases/tag/v9.0.0",
            TAG + "v9.0.0-beta",
            TAG + "v9.0.0/extra",
            TAG + "v9.0.0?x=1",
            TAG,
        ):
            with self.subTest(final=final):
                service, _ = service_for_release(final_url=final)
                with self.assertRaises(UpdateError):
                    service.check("linux", "x86_64")

    def test_rejects_non_three_part_numeric_versions(self) -> None:
        for tag in ("1.1.0", "V1.1.0", "v1.1", "v1.1.0.0", "v01.1.0", "v1.a.0"):
            with self.subTest(tag=tag):
                service, _ = service_for_release(tag)
                with self.assertRaisesRegex(UpdateError, "version|tag"):
                    service.check("linux", "x86_64")

    def test_rejects_malformed_running_version(self) -> None:
        for version in ("v1.0.5", "1.0", "1.0.5.0", "01.0.5"):
            with self.subTest(version=version):
                service, opener = service_for_release(current_version=version)
                with self.assertRaisesRegex(UpdateError, "current version"):
                    service.check("linux", "x86_64")
                self.assertEqual(opener.calls, [])

    def test_check_rejects_malformed_or_duplicate_checksum_entries(self) -> None:
        linux = "Cat-Type-Linux-x64.tar.gz"
        for sums in (
            checksums_for(linux, linux),
            checksums_for(linux) + b"not a checksum line\n",
            f"{digest_for(linux)} {linux}\n".encode("ascii"),
            "Ã©".encode("utf-8"),
        ):
            with self.subTest(sums=sums):
                service, _ = service_for_release(checksums=sums)
                with self.assertRaises(UpdateError):
                    service.check("linux", "x86_64")

    def test_rejects_oversized_checksum_file(self) -> None:
        sums = b" " * (1024 * 1024 + 1)
        service, _ = service_for_release(checksums=sums)

        with self.assertRaisesRegex(UpdateError, "large"):
            service.check("linux", "x86_64")

    def test_rejects_non_https_checksum_redirect_target(self) -> None:
        sums = checksums_for(*PACKAGE_NAMES)
        opener = FakeOpener(
            [
                FakeResponse(b"", url=TAG + "v1.1.0"),
                FakeResponse(sums, url="http://untrusted.example/sums"),
            ]
        )

        with self.assertRaisesRegex(UpdateError, "HTTPS"):
            UpdateService("1.0.5", opener=opener).check("linux", "x86_64")

    def test_network_failure_is_an_update_error(self) -> None:
        def failing_opener(request: Request, *, timeout: float) -> FakeResponse:
            raise OSError("offline")

        with self.assertRaisesRegex(UpdateError, "check for updates"):
            UpdateService("1.0.5", opener=failing_opener).check("linux", "x86_64")

    def test_rejects_unsupported_platforms_and_architectures(self) -> None:
        for platform, machine in (
            ("darwin", "i686"),
            ("win32", "arm64"),
            ("win32", "x86"),
            ("linux", "i686"),
        ):
            with self.subTest(platform=platform, machine=machine):
                service, _ = service_for_release()
                with self.assertRaisesRegex(UpdateError, "unsupported"):
                    service.check(platform, machine)

    def test_extreme_numeric_versions_are_controlled_update_errors(self) -> None:
        huge_component = "9" * 5000
        service, _ = service_for_release(f"v{huge_component}.1.0")
        with self.assertRaisesRegex(UpdateError, "release version|tag"):
            service.check("linux", "x86_64")

        service, opener = service_for_release(
            current_version=f"{huge_component}.1.0"
        )
        with self.assertRaisesRegex(UpdateError, "current version"):
            service.check("linux", "x86_64")
        self.assertEqual(opener.calls, [])

    def test_release_values_are_immutable(self) -> None:
        asset = ReleaseAsset("package", "https://example.test/package")
        update = AvailableUpdate(
            "1.1.0", "v1.1.0", "https://example.test/release", asset, "0" * 64
        )

        with self.assertRaises((AttributeError, TypeError)):
            asset.name = "changed"  # type: ignore[misc]
        with self.assertRaises((AttributeError, TypeError)):
            update.version = "9.9.9"  # type: ignore[misc]


class UpdateStateStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.path = Path(temporary_directory.name) / "update-state.json"
        self.store = UpdateStateStore(self.path)

    def test_check_is_due_only_after_twenty_four_hours(self) -> None:
        checked_at = datetime(2026, 8, 12, tzinfo=timezone.utc)
        self.store.record_success(checked_at)

        self.assertFalse(
            self.store.is_due(checked_at + timedelta(hours=23, minutes=59))
        )
        self.assertTrue(self.store.is_due(checked_at + timedelta(hours=24)))

    def test_missing_or_corrupt_state_is_due(self) -> None:
        self.assertTrue(
            self.store.is_due(datetime(2026, 8, 12, tzinfo=timezone.utc))
        )
        for corrupt in (
            "{bad json",
            "[]",
            '{}',
            '{"last_successful_check": "not-a-time"}',
            '{"last_successful_check": "2026-08-12T00:00:00"}',
        ):
            with self.subTest(corrupt=corrupt):
                self.path.write_text(corrupt, encoding="utf-8")
                self.assertTrue(
                    self.store.is_due(datetime(2026, 8, 12, tzinfo=timezone.utc))
                )

    def test_record_success_normalizes_timestamp_to_utc(self) -> None:
        singapore = timezone(timedelta(hours=8))

        self.store.record_success(datetime(2026, 8, 12, tzinfo=singapore))

        self.assertEqual(
            json.loads(self.path.read_text(encoding="utf-8")),
            {"last_successful_check": "2026-08-11T16:00:00+00:00"},
        )
        self.assertFalse(
            self.store.is_due(datetime(2026, 8, 12, tzinfo=timezone.utc))
        )

    def test_state_write_atomically_replaces_existing_file(self) -> None:
        original = '{"last_successful_check": "2026-08-01T00:00:00+00:00"}\n'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(original, encoding="utf-8")
        real_replace = Path.replace

        with patch.object(
            Path,
            "replace",
            autospec=True,
            side_effect=lambda source, target: real_replace(source, target),
        ) as replace:
            self.store.record_success(datetime(2026, 8, 12, tzinfo=timezone.utc))

        replace.assert_called_once()
        temporary, destination = replace.call_args.args
        self.assertEqual(destination, self.path)
        self.assertEqual(temporary.parent, self.path.parent)
        self.assertNotEqual(temporary, self.path)
        self.assertFalse(temporary.exists())
        self.assertNotEqual(self.path.read_text(encoding="utf-8"), original)

    def test_interleaved_state_writes_use_independent_sibling_staging_paths(
        self,
    ) -> None:
        first_ready = threading.Event()
        release_first = threading.Event()
        staged_paths: list[Path] = []
        errors: list[BaseException] = []
        real_replace = Path.replace

        def interleaved_replace(source: Path, destination: Path) -> Path:
            staged_paths.append(source)
            if len(staged_paths) == 1:
                first_ready.set()
                if not release_first.wait(timeout=2):
                    raise AssertionError("second state write did not run")
            return real_replace(source, destination)

        def write_first() -> None:
            try:
                self.store.record_success(
                    datetime(2026, 8, 12, tzinfo=timezone.utc)
                )
            except BaseException as error:
                errors.append(error)

        with patch.object(
            Path, "replace", autospec=True, side_effect=interleaved_replace
        ):
            first_thread = threading.Thread(target=write_first)
            first_thread.start()
            self.assertTrue(first_ready.wait(timeout=2))
            try:
                self.store.record_success(
                    datetime(2026, 8, 13, tzinfo=timezone.utc)
                )
            finally:
                release_first.set()
                first_thread.join(timeout=2)

        self.assertFalse(first_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(staged_paths), 2)
        self.assertNotEqual(staged_paths[0], staged_paths[1])
        self.assertTrue(all(path.parent == self.path.parent for path in staged_paths))

    def test_state_cleanup_failure_does_not_mask_replace_failure(self) -> None:
        with patch.object(Path, "replace", side_effect=OSError("replace failed")):
            with patch.object(Path, "unlink", side_effect=OSError("cleanup failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    self.store.record_success(
                        datetime(2026, 8, 12, tzinfo=timezone.utc)
                    )

    def test_state_cleanup_only_failure_is_a_controlled_update_error(self) -> None:
        real_replace = Path.replace

        with patch.object(
            Path,
            "replace",
            autospec=True,
            side_effect=lambda source, target: real_replace(source, target),
        ):
            with patch.object(
                Path, "unlink", side_effect=OSError("cleanup failed")
            ):
                with self.assertRaisesRegex(UpdateError, "clean up.*state"):
                    self.store.record_success(
                        datetime(2026, 8, 12, tzinfo=timezone.utc)
                    )

    def test_failed_atomic_replace_preserves_existing_state(self) -> None:
        original = '{"last_successful_check": "2026-08-01T00:00:00+00:00"}\n'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(original, encoding="utf-8")

        with patch.object(Path, "replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                self.store.record_success(
                    datetime(2026, 8, 12, tzinfo=timezone.utc)
                )

        self.assertEqual(self.path.read_text(encoding="utf-8"), original)

    def test_rejects_naive_datetimes(self) -> None:
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.store.is_due(datetime(2026, 8, 12))
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.store.record_success(datetime(2026, 8, 12))

    def test_default_state_is_beside_settings_file(self) -> None:
        self.assertEqual(
            UpdateStateStore().path,
            default_settings_path().with_name("update-state.json"),
        )


def available_update(package_body: bytes) -> AvailableUpdate:
    return AvailableUpdate(
        version="1.1.0",
        tag_name="v1.1.0",
        html_url=TAG + "v1.1.0",
        package=ReleaseAsset(
            "Cat-Type-Linux-x64.tar.gz",
            DOWNLOAD + "v1.1.0/Cat-Type-Linux-x64.tar.gz",
        ),
        sha256=hashlib.sha256(package_body).hexdigest(),
    )


class VerifiedDownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.cache = Path(temporary_directory.name) / "cache"
        self.package_body = b"verified package bytes"
        self.package_name = "Cat-Type-Linux-x64.tar.gz"
        self.update = available_update(self.package_body)

    def service(
        self, responses: list[FakeResponse]
    ) -> tuple[UpdateService, FakeOpener]:
        opener = FakeOpener(responses)
        return (
            UpdateService(
                current_version="1.0.5", opener=opener, cache_dir=self.cache
            ),
            opener,
        )

    def package_response(self, body: bytes | None = None, **kwargs: Any) -> FakeResponse:
        body = self.package_body if body is None else body
        kwargs.setdefault("content_length", len(body))
        kwargs.setdefault("url", "https://release-assets.githubusercontent.com/package")
        return FakeResponse(body, **kwargs)

    def test_atomically_places_verified_package_with_one_request(self) -> None:
        service, opener = self.service(
            [
                ChunkedResponse(
                    self.package_body,
                    chunk_size=5,
                    content_length=len(self.package_body),
                )
            ]
        )
        real_replace = Path.replace

        with patch.object(
            Path,
            "replace",
            autospec=True,
            side_effect=lambda source, target: real_replace(source, target),
        ) as replace:
            downloaded = service.download_verified(self.update)

        self.assertEqual(downloaded, self.cache / self.package_name)
        self.assertEqual(downloaded.read_bytes(), self.package_body)
        ((request, timeout),) = opener.calls
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(request.full_url, self.update.package.url)
        self.assertEqual(timeout, 10)
        self.assertEqual(headers["user-agent"], "Cat-Type/1.0.5")
        temporary, destination = replace.call_args.args
        self.assertEqual(destination, self.cache / self.package_name)
        self.assertEqual(temporary.parent, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [downloaded])

    def test_interleaved_downloads_use_independent_sibling_staging_paths(
        self,
    ) -> None:
        first_service, _ = self.service([self.package_response()])
        second_service, _ = self.service([self.package_response()])
        first_ready = threading.Event()
        release_first = threading.Event()
        staged_paths: list[Path] = []
        errors: list[BaseException] = []
        real_replace = Path.replace

        def interleaved_replace(source: Path, destination: Path) -> Path:
            staged_paths.append(source)
            if len(staged_paths) == 1:
                first_ready.set()
                if not release_first.wait(timeout=2):
                    raise AssertionError("second download did not run")
            return real_replace(source, destination)

        def download_first() -> None:
            try:
                first_service.download_verified(self.update)
            except BaseException as error:
                errors.append(error)

        with patch.object(
            Path, "replace", autospec=True, side_effect=interleaved_replace
        ):
            first_thread = threading.Thread(target=download_first)
            first_thread.start()
            self.assertTrue(first_ready.wait(timeout=2))
            try:
                second_service.download_verified(self.update)
            finally:
                release_first.set()
                first_thread.join(timeout=2)

        self.assertFalse(first_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertNotEqual(staged_paths[0], staged_paths[1])
        self.assertEqual(
            (self.cache / self.package_name).read_bytes(), self.package_body
        )

    def test_reports_monotonic_streamed_progress_with_declared_total(self) -> None:
        service, _ = self.service(
            [
                ChunkedResponse(
                    self.package_body,
                    chunk_size=4,
                    content_length=len(self.package_body),
                )
            ]
        )
        values: list[tuple[int, int]] = []

        service.download_verified(
            self.update, lambda received, total: values.append((received, total))
        )

        size = len(self.package_body)
        self.assertEqual(values[0], (0, size))
        self.assertEqual(values[-1], (size, size))
        self.assertEqual(values, sorted(values))

    def test_download_without_content_length_verifies_digest(self) -> None:
        service, _ = self.service(
            [ChunkedResponse(self.package_body, chunk_size=4)]
        )
        values: list[tuple[int, int]] = []

        downloaded = service.download_verified(
            self.update, lambda received, total: values.append((received, total))
        )

        self.assertEqual(downloaded.read_bytes(), self.package_body)
        self.assertTrue(values)
        self.assertTrue(all(total == 0 for _, total in values))
        self.assertEqual(values[-1][0], len(self.package_body))

    def test_rejects_package_above_max_size_declared_or_streamed(self) -> None:
        body = b"123456789"
        for response in (
            FakeResponse(body, content_length=9, url="https://example.test/p"),
            ChunkedResponse(body, chunk_size=4, url="https://example.test/p"),
        ):
            with self.subTest(declared="Content-Length" in response.headers):
                service, _ = self.service([response])
                with patch.object(auto_update, "MAX_PACKAGE_BYTES", 8):
                    with self.assertRaisesRegex(UpdateError, "too large"):
                        service.download_verified(available_update(body))
                self.assertEqual(list(self.cache.iterdir()), [])

    def test_rejects_package_shorter_than_declared_length(self) -> None:
        service, _ = self.service(
            [self.package_response(self.package_body[:10], content_length=20)]
        )

        with self.assertRaisesRegex(UpdateError, "package size"):
            service.download_verified(self.update)

        self.assertEqual(list(self.cache.iterdir()), [])

    def test_rejects_package_longer_than_declared_length(self) -> None:
        service, _ = self.service(
            [self.package_response(self.package_body + b"x", content_length=5)]
        )

        with self.assertRaisesRegex(UpdateError, "package size"):
            service.download_verified(self.update)

        self.assertEqual(list(self.cache.iterdir()), [])

    def test_cache_creation_failure_is_an_update_error(self) -> None:
        service, opener = self.service([self.package_response()])

        with patch.object(Path, "mkdir", side_effect=OSError("read-only")):
            with self.assertRaisesRegex(UpdateError, "cache"):
                service.download_verified(self.update)

        self.assertEqual(opener.calls, [])

    def test_interrupted_package_download_removes_partial_file(self) -> None:
        service, _ = self.service(
            [
                ChunkedResponse(
                    self.package_body,
                    chunk_size=4,
                    content_length=len(self.package_body),
                    fail_after_reads=2,
                )
            ]
        )

        with self.assertRaisesRegex(UpdateError, "download package"):
            service.download_verified(self.update)

        self.assertEqual(list(self.cache.iterdir()), [])

    def test_checksum_mismatch_removes_partial_package(self) -> None:
        service, _ = self.service([self.package_response()])

        with self.assertRaisesRegex(UpdateError, "checksum"):
            service.download_verified(available_update(b"different bytes"))

        self.assertEqual(list(self.cache.iterdir()), [])

    def test_cleanup_failure_does_not_mask_checksum_mismatch(self) -> None:
        service, _ = self.service([self.package_response()])

        with patch.object(Path, "unlink", side_effect=OSError("cleanup failed")):
            with self.assertRaisesRegex(UpdateError, "checksum does not match"):
                service.download_verified(available_update(b"different bytes"))

    def test_cleanup_only_failure_is_a_controlled_update_error(self) -> None:
        service, _ = self.service([self.package_response()])
        real_replace = Path.replace

        with patch.object(
            Path,
            "replace",
            autospec=True,
            side_effect=lambda source, target: real_replace(source, target),
        ):
            with patch.object(
                Path, "unlink", side_effect=OSError("cleanup failed")
            ):
                with self.assertRaisesRegex(UpdateError, "clean up"):
                    service.download_verified(self.update)

    def test_rejects_non_https_redirect_target(self) -> None:
        service, opener = self.service(
            [self.package_response(url="http://untrusted.example/package")]
        )

        with self.assertRaisesRegex(UpdateError, "HTTPS"):
            service.download_verified(self.update)

        self.assertEqual(len(opener.calls), 1)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_rejects_invalid_package_name_or_url(self) -> None:
        for package in (
            ReleaseAsset("../evil.exe", DOWNLOAD + "v1.1.0/evil.exe"),
            ReleaseAsset(self.package_name, "http://example.test/package"),
        ):
            with self.subTest(package=package):
                service, opener = self.service([])
                update = AvailableUpdate(
                    "1.1.0", "v1.1.0", TAG + "v1.1.0", package, self.update.sha256
                )
                with self.assertRaises(UpdateError):
                    service.download_verified(update)
                self.assertEqual(opener.calls, [])


class InstallAttemptStateTests(unittest.TestCase):
    NOW = datetime(2026, 11, 25, tzinfo=timezone.utc)

    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.path = Path(temporary_directory.name) / "update-state.json"
        self.store = UpdateStateStore(self.path)

    def test_install_attempt_is_taken_once_and_keeps_last_check(self) -> None:
        self.store.record_success(self.NOW)
        self.store.record_install_attempt("1.2.0")

        self.assertEqual(self.store.take_install_attempt(), "1.2.0")
        self.assertIsNone(self.store.take_install_attempt())
        self.assertFalse(self.store.is_due(self.NOW))

    def test_record_success_keeps_a_pending_install_attempt(self) -> None:
        self.store.record_install_attempt("1.2.0")
        self.store.record_success(self.NOW)

        self.assertEqual(self.store.take_install_attempt(), "1.2.0")

    def test_old_skipped_version_state_is_dropped_on_next_write(self) -> None:
        self.path.write_text(
            json.dumps(
                {
                    "skipped_version": "1.2.0",
                    "last_successful_check": self.NOW.isoformat(),
                }
            ),
            encoding="utf-8",
        )

        self.store.record_install_attempt("1.3.0")

        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(
            state,
            {
                "install_attempt": "1.3.0",
                "last_successful_check": self.NOW.isoformat(),
            },
        )
        self.assertFalse(hasattr(self.store, "skipped_version"))



class VersionComparisonTests(unittest.TestCase):
    def test_is_newer_version(self) -> None:
        self.assertTrue(is_newer_version("1.0.61", "1.0.60"))
        self.assertFalse(is_newer_version("1.0.60", "1.0.60"))
        self.assertFalse(is_newer_version("1.0.9", "1.0.10"))
        self.assertTrue(is_newer_version("1.0.10", "1.0.9"))
        with self.assertRaises(UpdateError):
            is_newer_version("1.0", "1.0.60")



class TrustedCertificateTests(unittest.TestCase):
    """The packaged app's OpenSSL looks for CA certificates in a folder that
    only exists where its Python was built, so update requests must bring
    their own trust bundle."""

    def _without_default_ca_paths(self) -> Any:
        missing = str(Path(tempfile.gettempdir()) / "cat-type-no-such-ca")
        return patch.dict(
            os.environ, {"SSL_CERT_FILE": missing, "SSL_CERT_DIR": missing}
        )

    def test_https_context_trusts_public_cas_without_default_paths(self) -> None:
        with self._without_default_ca_paths():
            context = auto_update.https_context()

        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertGreater(len(context.get_ca_certs()), 50)

    def test_default_opener_verifies_with_the_bundled_cas(self) -> None:
        calls: list[dict[str, Any]] = []

        def fake_urlopen(request: Request, **kwargs: Any) -> FakeResponse:
            calls.append(kwargs)
            return FakeResponse(b"", url=TAG + "v1.0.0")

        with self._without_default_ca_paths(), patch.object(
            auto_update, "urlopen", fake_urlopen
        ):
            result = UpdateService("1.0.0").check("linux", "x86_64")

        self.assertIsNone(result)
        self.assertEqual(len(calls), 1)
        context = calls[0]["context"]
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertGreater(len(context.get_ca_certs()), 50)
        self.assertEqual(calls[0]["timeout"], auto_update.HTTP_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
