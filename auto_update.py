"""Discover stable Cat Type releases and download verified update packages."""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import certifi

from app_version import APP_VERSION
from cat_settings import default_settings_path


# The github.com release links, not the REST API: anonymous API calls are
# limited to 60 an hour per IP and fail often in practice.
RELEASES_URL = "https://github.com/fungusta/cat-type/releases/latest"
RELEASE_TAG_URL_PREFIX = "https://github.com/fungusta/cat-type/releases/tag/"
RELEASE_DOWNLOAD_URL_PREFIX = (
    "https://github.com/fungusta/cat-type/releases/download/"
)
CHECKSUMS_NAME = "SHA256SUMS.txt"
HTTP_TIMEOUT_SECONDS = 10
MAX_METADATA_BYTES = 1024 * 1024
MAX_PACKAGE_BYTES = 256 * 1024 * 1024
CHECK_INTERVAL = timedelta(hours=24)
_VERSION_PATTERN = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
_CHECKSUM_LINE_PATTERN = re.compile(r"([0-9a-fA-F]{64})  ([^\r\n]+)")


class UpdateError(Exception):
    """An update could not be safely discovered or verified."""


class UpdateCancelled(Exception):
    """The user cancelled an update download."""


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str


@dataclass(frozen=True)
class AvailableUpdate:
    version: str
    tag_name: str
    html_url: str
    package: ReleaseAsset
    sha256: str


@dataclass(frozen=True)
class InstallerAvailability:
    """Whether this installation can safely replace itself."""

    can_install: bool
    status: str


@dataclass(frozen=True)
class UpdateEvent:
    """An immutable result passed from an update worker to the Tk thread."""

    operation_id: int
    kind: Literal[
        "not-due",
        "unavailable",
        "check-result",
        "error",
        "cancelled",
        "progress",
        "stage",
        "ready",
    ]
    message: str = ""
    update: AvailableUpdate | None = None
    received: int = 0
    total: int = 0
    manual: bool = False
    prepared: object | None = None


UpdatePhase = Literal["idle", "checking", "available", "downloading", "ready"]


@dataclass(frozen=True)
class UpdateUiState:
    """What the Settings button, status line and tray item show.

    ``available`` offers Update, ``downloading`` covers download, verify and
    prepare, and ``ready`` offers Restart to update.
    """

    phase: UpdatePhase
    status: str
    version: str | None = None


def _require_aware(moment: datetime) -> None:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("update timestamps must include a timezone")


def _parse_version(value: str, *, label: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise UpdateError(f"invalid {label}")
    matched = _VERSION_PATTERN.fullmatch(value)
    if matched is None:
        raise UpdateError(f"invalid {label}: {value!r}")
    components = matched.groups()
    if any(len(component) > 9 for component in components):
        raise UpdateError(f"invalid {label}: numeric component is too large")
    try:
        major, minor, patch = (int(component) for component in components)
    except ValueError as error:
        raise UpdateError(
            f"invalid {label}: numeric component is too large"
        ) from error
    return major, minor, patch


def is_newer_version(candidate: str, current: str) -> bool:
    """Return whether ``candidate`` is a strictly newer release than ``current``."""
    return _parse_version(candidate, label="candidate version") > _parse_version(
        current, label="current version"
    )


def _is_https_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username


def _response_length(response: object) -> int | None:
    headers = getattr(response, "headers", {})
    raw_length = headers.get("Content-Length")
    if raw_length is None:
        return None
    try:
        length = int(raw_length)
    except (TypeError, ValueError) as error:
        raise UpdateError("invalid HTTP Content-Length") from error
    if length < 0:
        raise UpdateError("invalid HTTP Content-Length")
    return length


def _read_bounded(response: object, maximum: int, *, label: str) -> bytes:
    declared = _response_length(response)
    if declared is not None and declared > maximum:
        raise UpdateError(f"{label} is too large")
    payload = bytearray()
    try:
        while len(payload) <= maximum:
            remaining = maximum + 1 - len(payload)
            chunk = response.read(min(64 * 1024, remaining))  # type: ignore[attr-defined]
            if not chunk:
                break
            payload.extend(chunk)
    except (OSError, ValueError) as error:
        raise UpdateError(f"could not read {label}") from error
    if len(payload) > maximum:
        raise UpdateError(f"{label} is too large")
    return bytes(payload)


class UpdateStateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_settings_path().with_name("update-state.json")

    def _read_state(self) -> dict[str, object]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def is_due(self, now: datetime) -> bool:
        _require_aware(now)
        try:
            raw_timestamp = self._read_state()["last_successful_check"]
            if not isinstance(raw_timestamp, str):
                return True
            checked_at = datetime.fromisoformat(raw_timestamp)
            _require_aware(checked_at)
        except (ValueError, TypeError, KeyError):
            return True
        elapsed = now.astimezone(timezone.utc) - checked_at.astimezone(timezone.utc)
        return elapsed >= CHECK_INTERVAL

    def record_success(self, now: datetime) -> None:
        _require_aware(now)
        payload = self._preserved_state("install_attempt")
        payload["last_successful_check"] = now.astimezone(timezone.utc).isoformat()
        self._write_state(payload)

    def record_install_attempt(self, version: str) -> None:
        """Remember the version being installed so the next launch can tell
        whether the install actually happened."""
        if not isinstance(version, str) or not version:
            raise ValueError("install attempt must be a nonempty version string")
        payload = self._preserved_state("last_successful_check")
        payload["install_attempt"] = version
        self._write_state(payload)

    def take_install_attempt(self) -> str | None:
        """Return and forget the recorded install attempt, if any."""
        value = self._read_state().get("install_attempt")
        if not isinstance(value, str) or not value:
            return None
        self._write_state(self._preserved_state("last_successful_check"))
        return value

    def _preserved_state(self, *keys: str) -> dict[str, object]:
        state = self._read_state()
        return {
            key: state[key]
            for key in keys
            if isinstance(state.get(key), str) and state[key]
        }

    def _write_state(self, payload: dict[str, object]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=self.path.parent,
        )
        temporary = Path(temporary_name)
        primary_error: BaseException | None = None
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as state_file:
                state_file.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
            temporary.replace(self.path)
        except BaseException as error:
            primary_error = error
            raise
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if primary_error is None:
                    raise UpdateError(
                        "could not clean up update state staging file"
                    ) from cleanup_error


def https_context() -> ssl.SSLContext:
    """Return a verifying TLS context that trusts Mozilla's public CAs.

    The packaged app's OpenSSL looks for CA certificates under the folder of
    the Python it was built with (on macOS, python.org's
    /Library/Frameworks/Python.framework/.../etc/openssl), which a user's Mac
    does not have, so every HTTPS request failed verification. certifi's
    bundle ships inside the app; the system defaults are still loaded too
    (Windows' certificate store, and any local trust settings).
    """
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context


def _open_https(request: Request, *, timeout: float) -> object:
    return urlopen(request, timeout=timeout, context=https_context())


class UpdateService:
    def __init__(
        self,
        current_version: str = APP_VERSION,
        opener: Callable[..., object] = _open_https,
        cache_dir: Path | None = None,
    ) -> None:
        self.current_version = current_version
        self.opener = opener
        self.cache_dir = cache_dir or default_settings_path().parent / "update-cache"

    def check(self, platform: str, machine: str) -> AvailableUpdate | None:
        """Return the newest stable release if it is newer and ready for us.

        ``/releases/latest`` only ever redirects to the newest published,
        non-prerelease tag, so following it with a HEAD request names the
        version without downloading a page or calling the API. A release
        whose SHA256SUMS.txt does not list this platform's package yet is
        treated as not available.
        """
        current = _parse_version(self.current_version, label="current version")
        package_name = self._package_name(platform, machine)
        request = Request(
            RELEASES_URL,
            method="HEAD",
            headers={"User-Agent": f"Cat-Type/{self.current_version}"},
        )
        try:
            with self.opener(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                final_url = self._require_https_final_url(response)
        except UpdateError:
            raise
        except (HTTPError, URLError, OSError, TimeoutError, ValueError) as error:
            raise UpdateError("could not check for updates") from error

        if not final_url.startswith(RELEASE_TAG_URL_PREFIX):
            raise UpdateError("latest release link did not name a release tag")
        tag_name = final_url[len(RELEASE_TAG_URL_PREFIX):]
        if not tag_name.startswith("v"):
            raise UpdateError("invalid release tag")
        version = tag_name[1:]
        available = _parse_version(version, label="release version")
        if available <= current:
            return None

        release_files = RELEASE_DOWNLOAD_URL_PREFIX + tag_name + "/"
        checksums = self._download_checksums(release_files + CHECKSUMS_NAME)
        sha256 = self._expected_checksum(checksums, package_name)
        if sha256 is None:
            return None
        return AvailableUpdate(
            version=version,
            tag_name=tag_name,
            html_url=final_url,
            package=ReleaseAsset(package_name, release_files + package_name),
            sha256=sha256,
        )

    @staticmethod
    def _package_name(platform: str, machine: str) -> str:
        platform_key = platform.lower()
        machine_key = machine.lower()
        if platform_key == "win32" and machine_key in {"amd64", "x86_64"}:
            return "Cat-Type-Windows-x64.exe"
        if platform_key == "darwin" and machine_key == "x86_64":
            return "Cat-Type-macOS-x64.dmg"
        if platform_key == "darwin" and machine_key in {"aarch64", "arm64"}:
            return "Cat-Type-macOS-arm64.dmg"
        if platform_key == "linux" and machine_key in {"amd64", "x86_64"}:
            return "Cat-Type-Linux-x64.tar.gz"
        if platform_key == "linux" and machine_key in {"aarch64", "arm64"}:
            return "Cat-Type-Linux-arm64.tar.gz"
        raise UpdateError(f"unsupported update platform: {platform}/{machine}")

    def download_verified(
        self,
        update: AvailableUpdate,
        progress: Callable[[int, int], None] | None = None,
    ) -> Path:
        """Download the package and return it only if its SHA-256 matches.

        ``progress(received, total)`` reports ``total`` as 0 when the server
        does not say how large the package is.
        """
        package = update.package
        if (
            not isinstance(package.name, str)
            or not package.name
            or Path(package.name).name != package.name
        ):
            raise UpdateError("invalid package filename")
        if not _is_https_url(package.url):
            raise UpdateError("invalid package asset")
        if not isinstance(update.sha256, str) or not _SHA256_PATTERN.fullmatch(
            update.sha256
        ):
            raise UpdateError("invalid package checksum")

        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise UpdateError("could not create update cache") from error
        destination = self.cache_dir / package.name
        try:
            descriptor, partial_name = tempfile.mkstemp(
                prefix=f".{package.name}.",
                suffix=".part",
                dir=self.cache_dir,
            )
        except OSError as error:
            raise UpdateError("could not create package staging file") from error
        partial = Path(partial_name)
        digest = hashlib.sha256()
        received = 0
        primary_error: BaseException | None = None
        try:
            request = self._download_request(package.url)
            with os.fdopen(descriptor, "wb") as package_file:
                with self.opener(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                    self._require_https_final_url(response)
                    declared = _response_length(response)
                    if declared is not None and declared > MAX_PACKAGE_BYTES:
                        raise UpdateError("package is too large")
                    total = declared or 0
                    if progress is not None:
                        progress(0, total)
                    while True:
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        received += len(chunk)
                        if received > MAX_PACKAGE_BYTES:
                            raise UpdateError("package is too large")
                        if declared is not None and received > declared:
                            raise UpdateError(
                                "package size does not match the download"
                            )
                        package_file.write(chunk)
                        digest.update(chunk)
                        if progress is not None:
                            progress(received, total)
            if declared is not None and received != declared:
                raise UpdateError("package size does not match the download")
            if digest.hexdigest() != update.sha256:
                raise UpdateError("package checksum does not match SHA256SUMS.txt")
            partial.replace(destination)
            return destination
        except UpdateError as error:
            primary_error = error
            raise
        except (HTTPError, URLError, OSError, TimeoutError, ValueError) as error:
            primary_error = UpdateError("could not download package")
            raise primary_error from error
        except BaseException as error:
            primary_error = error
            raise
        finally:
            try:
                partial.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if primary_error is None:
                    raise UpdateError(
                        "could not clean up package staging file"
                    ) from cleanup_error

    def _download_checksums(self, url: str) -> bytes:
        request = self._download_request(url)
        try:
            with self.opener(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                self._require_https_final_url(response)
                return _read_bounded(
                    response, MAX_METADATA_BYTES, label="checksum response"
                )
        except UpdateError:
            raise
        except (HTTPError, URLError, OSError, TimeoutError, ValueError) as error:
            raise UpdateError("could not download checksum file") from error

    def _download_request(self, url: str) -> Request:
        return Request(
            url,
            headers={
                "Accept": "application/octet-stream",
                "User-Agent": f"Cat-Type/{self.current_version}",
            },
        )

    @staticmethod
    def _require_https_final_url(response: object) -> str:
        geturl = getattr(response, "geturl", None)
        final_url = geturl() if callable(geturl) else getattr(response, "url", None)
        if not _is_https_url(final_url):
            raise UpdateError("download redirect did not remain on HTTPS")
        assert isinstance(final_url, str)
        return final_url

    @staticmethod
    def _expected_checksum(payload: bytes, package_name: str) -> str | None:
        try:
            text = payload.decode("ascii")
        except UnicodeDecodeError as error:
            raise UpdateError("checksum file is not ASCII") from error
        lines = text.splitlines()
        parsed: list[tuple[str, str]] = []
        for line in lines:
            matched = _CHECKSUM_LINE_PATTERN.fullmatch(line)
            if matched is None:
                raise UpdateError("malformed checksum entry")
            parsed.append((matched.group(1).lower(), matched.group(2)))
        matches = [digest for digest, name in parsed if name == package_name]
        if len(matches) > 1:
            raise UpdateError("duplicate checksum entry")
        return matches[0] if matches else None
