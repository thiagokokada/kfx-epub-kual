#!/usr/bin/env python3
"""Batch conversion entry point for the KUAL KFX to EPUB extension."""
from __future__ import annotations

import argparse
import contextlib
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import zipfile

# KFX Input stores its pure-Python pypdf dependency in this Calibre-oriented
# directory. Keep that upstream layout intact rather than copying a second
# dependency tree or requiring Calibre on the Kindle.
APP_DIR = Path(__file__).resolve().parent
CALIBRE_PLUGIN_MODULES = APP_DIR / "kfxlib" / "calibre-plugin-modules"
if str(CALIBRE_PLUGIN_MODULES) not in sys.path:
    sys.path.insert(0, str(CALIBRE_PLUGIN_MODULES))

from kfxlib import KFXDRMError, YJ_Book


LOG = logging.getLogger("kfx_epub")
LOCK_NAME = ".kfx-epub.lock"
STATUS_PATH: Path | None = None


class InputError(Exception):
    """The input is not a usable DRM-free KFX-ZIP archive."""


def configure_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    LOG.setLevel(logging.INFO)
    LOG.handlers.clear()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(formatter)
        LOG.addHandler(handler)


def update_status(message: str) -> None:
    """Atomically publish short, display-safe progress for the shell wrapper."""
    if STATUS_PATH is None:
        return
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".kfx-epub-status.", dir=STATUS_PATH.parent)
    try:
        with os.fdopen(fd, "w", encoding="ascii", errors="replace") as status:
            status.write(message[:360] + "\n")
        os.replace(temporary, STATUS_PATH)
        fbink = os.environ.get("KFX_EPUB_FBINK")
        if fbink and os.access(fbink, os.X_OK):
            # This is the same bottom-overlay invocation used by the DeDRM
            # extension. Separate string arguments are rendered on separate
            # lines; padding four rows also clears a previous longer status.
            lines = message.splitlines()[:4]
            lines.extend([""] * (4 - len(lines)))
            subprocess.run(
                [fbink, "-qpm", "-y", "-5", *lines],
                check=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)


def kfx_zip_files(source_dir: Path) -> list[Path]:
    if not source_dir.exists():
        return []
    return sorted(
        (path for path in source_dir.iterdir() if path.is_file() and path.name.lower().endswith(".kfx-zip")),
        key=lambda path: path.name.casefold(),
    )


def output_for(source: Path) -> Path:
    # Strip only the final, case-insensitive .kfx-zip suffix.
    return source.with_name(source.name[: -len(".kfx-zip")] + ".epub")


def validate_kfx_zip(source: Path) -> None:
    if not zipfile.is_zipfile(source):
        raise InputError("not a ZIP archive")
    try:
        with zipfile.ZipFile(source) as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise InputError(f"corrupt ZIP member: {bad_member}")
            if not any(info.filename.lower().endswith(".kfx") for info in archive.infolist()):
                raise InputError("ZIP contains no .kfx members")
    except (OSError, zipfile.BadZipFile) as exc:
        raise InputError(str(exc)) from exc


def status_label(name: str, limit: int = 54) -> str:
    return name if len(name) <= limit else name[: limit - 3] + "..."


def convert_one(source: Path, progress: str | None = None) -> str:
    progress = progress or source.name
    label = status_label(source.name)
    destination = output_for(source)
    if destination.exists():
        LOG.info("SKIP %s (output already exists: %s)", source.name, destination.name)
        return "skipped"

    update_status(f"{label}\nKFX to EPUB: {progress}\nChecking archive...")
    validate_kfx_zip(source)
    LOG.info("CONVERT %s", source.name)
    update_status(f"{label}\nKFX to EPUB: {progress}\nReading book data...")
    book = YJ_Book(str(source))
    update_status(
        f"{label}\nKFX to EPUB: {progress}\nConverting text, layout, and images..."
    )
    epub_data = book.convert_to_epub(epub2_desired=True)
    if not epub_data:
        raise RuntimeError("converter returned no EPUB data")

    update_status(f"{label}\nKFX to EPUB: {progress}\nWriting EPUB file...")
    # Keep incomplete output invisible to KOReader and never replace an EPUB
    # created by a concurrent/manual conversion.
    fd, tmp_name = tempfile.mkstemp(prefix=".%s." % destination.name, suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(epub_data)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        try:
            os.link(tmp_name, destination)
        except FileExistsError:
            LOG.info("SKIP %s (output appeared during conversion)", source.name)
            return "skipped"
        os.unlink(tmp_name)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_name)
        raise

    LOG.info("DONE %s -> %s (%d bytes)", source.name, destination.name, len(epub_data))
    return "converted"


@contextlib.contextmanager
def run_lock(source_dir: Path):
    lock = source_dir / LOCK_NAME
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        try:
            lock_pid = int(lock.read_text(encoding="ascii").strip())
            os.kill(lock_pid, 0)
        except (OSError, ValueError):
            # The owner died (or its lock was left incomplete).
            lock.unlink(missing_ok=True)
            fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        else:
            raise RuntimeError("another conversion is already running")
    try:
        with os.fdopen(fd, "w", encoding="ascii") as lock_file:
            lock_file.write(f"{os.getpid()}\n")
        yield
    finally:
        lock.unlink(missing_ok=True)


def run(source_dir: Path) -> int:
    source_dir.mkdir(parents=True, exist_ok=True)
    update_status("KFX to EPUB\nScanning /mnt/us/dedrm for KFX files...")
    files = kfx_zip_files(source_dir)
    if not files:
        LOG.info("No .kfx-zip files in %s", source_dir)
        update_status(f"KFX to EPUB: no KFX-ZIP files in {source_dir}")
        return 0

    counts = {"converted": 0, "skipped": 0, "failed": 0}
    update_status(f"KFX to EPUB: {len(files)} file(s) found")
    with run_lock(source_dir):
        for index, source in enumerate(files, start=1):
            progress = f"File {index} of {len(files)}"
            try:
                counts[convert_one(source, progress)] += 1
            except KFXDRMError:
                counts["failed"] += 1
                LOG.error("FAILED %s: DRM-protected KFX is not supported", source.name)
            except InputError as exc:
                counts["failed"] += 1
                LOG.error("FAILED %s: invalid KFX-ZIP: %s", source.name, exc)
            except Exception as exc:  # Continue processing the remaining books.
                counts["failed"] += 1
                LOG.error("FAILED %s: %s", source.name, exc)
                LOG.debug("Conversion traceback for %s:\n%s", source, traceback.format_exc())

    LOG.info(
        "SUMMARY converted=%d skipped=%d failed=%d",
        counts["converted"],
        counts["skipped"],
        counts["failed"],
    )
    update_status(
        "KFX to EPUB complete: "
        f"{counts['converted']} converted, {counts['skipped']} skipped, {counts['failed']} failed"
    )
    return 1 if counts["failed"] else 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["convert"])
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--status", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    global STATUS_PATH
    args = parse_args(sys.argv[1:] if argv is None else argv)
    STATUS_PATH = args.status
    configure_logging(args.log)
    try:
        return run(args.source_dir)
    except RuntimeError as exc:
        LOG.error("FAILED: %s", exc)
        update_status(f"KFX to EPUB failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
