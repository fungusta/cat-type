"""Compile the SwiftUI window library that ships inside Cat Type.app."""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PACKAGE = PROJECT_ROOT / "macos" / "CatTypeUI"
DEFAULT_OUTPUT = PROJECT_ROOT / "build" / "macos-ui" / "libCatTypeUI.dylib"
ARCHITECTURES = {"arm64": "arm64", "x86_64": "x86_64"}


def build_macos_ui(output: Path = DEFAULT_OUTPUT) -> Path:
    """Build the library for this Mac's architecture and return its path."""
    machine = platform.machine()
    arch = ARCHITECTURES.get(machine)
    if arch is None:
        raise RuntimeError(f"Unsupported macOS architecture: {machine}")
    triple = f"{arch}-apple-macosx14.0"
    command = [
        "xcrun", "swift", "build",
        "-c", "release",
        "--package-path", str(PACKAGE),
        "--triple", triple,
        "--product", "CatTypeUI",
    ]
    subprocess.run(command, check=True)
    bin_path = subprocess.run(
        command + ["--show-bin-path"], check=True, capture_output=True, text=True,
    ).stdout.strip()
    built = Path(bin_path) / "libCatTypeUI.dylib"
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # A new file, not one written over: macOS kills any process that loads a
    # signed library rewritten in place, because its cached signature no
    # longer matches.
    output.unlink(missing_ok=True)
    shutil.copy2(built, output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=DEFAULT_OUTPUT)
    print(build_macos_ui(parser.parse_args().output))


if __name__ == "__main__":
    main()
