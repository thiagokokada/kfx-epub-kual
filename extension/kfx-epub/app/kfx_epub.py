#!/usr/bin/env python3
"""Batch conversion entry point for the KUAL KFX to EPUB extension."""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

APP_DIR = Path(__file__).resolve().parent
CALIBRE_PLUGIN_MODULES = APP_DIR / "kfxlib" / "calibre-plugin-modules"


LOG = logging.getLogger("kfx_epub")
LOCK_NAME = ".kfx-epub.lock"
STATUS_PATH: Path | None = None


class InputError(Exception):
    """The input is not a usable DRM-free KFX-ZIP archive."""


class DRMProtectedError(Exception):
    """The selected KFX-ZIP still has DRM protection."""


def kfx_converter():
    """Load the expensive KFX stack only when conversion actually begins."""
    # KFX Input stores its pure-Python pypdf dependency in this Calibre-oriented
    # directory. Keep that upstream layout intact rather than copying a second
    # dependency tree or requiring Calibre on the Kindle.
    if str(CALIBRE_PLUGIN_MODULES) not in sys.path:
        sys.path.insert(0, str(CALIBRE_PLUGIN_MODULES))
    from kfxlib import KFXDRMError, YJ_Book

    return KFXDRMError, YJ_Book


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


def kfx_zip_files(source_dir: Path, progress=None) -> list[Path]:
    if not source_dir.exists():
        return []
    entries = sorted(source_dir.iterdir(), key=lambda path: path.name.casefold())
    files = []
    for index, path in enumerate(entries, start=1):
        if progress is not None:
            progress(index, len(entries), path)
        if path.is_file() and path.name.lower().endswith(".kfx-zip"):
            files.append(path)
    return files


def output_for(source: Path) -> Path:
    # Strip only the final, case-insensitive .kfx-zip suffix.
    return source.with_name(source.name[: -len(".kfx-zip")] + ".epub")


def book_menu_name(source: Path) -> str:
    return source.name[: -len(".kfx-zip")]


def write_book_menu(source_dir: Path, menu_path: Path) -> int:
    """Write a KUAL menu whose Books submenu reflects the current source folder."""

    def scan_progress(index: int, total: int, path: Path) -> None:
        LOG.info("SCAN %d/%d %s", index, total, path.name)
        if index == 1 or index == total or index % 10 == 0:
            update_status(
                f"Refreshing book list\nKFX to EPUB: Checking {index} of {total}\n"
                f"{status_label(path.name)}"
            )

    update_status("Refreshing book list\nScanning /mnt/us/dedrm for KFX files...")
    books = kfx_zip_files(source_dir, scan_progress)
    book_items = [
        {
            "name": "Refresh book list",
            "priority": 1,
            "action": "./bin/kfx-epub.sh",
            "params": "refresh-menu",
            # KUAL Next refreshes a background action before the bundled
            # Python can finish generating the menu.  Exit as DeDRM does;
            # reopening KUAL then loads this completed dynamic menu.
            "exitmenu": True,
        }
    ]
    for priority, source in enumerate(books, start=2):
        book_items.append(
            {
                "name": book_menu_name(source),
                "priority": priority,
                "action": "./bin/kfx-epub.sh",
                "params": "convert-file --source-file " + shlex.quote(str(source)),
                "exitmenu": True,
            }
        )

    menu = {
        "items": [
            {
                "name": "KFX to EPUB",
                "priority": 20,
                "items": [
                    {
                        "name": "Convert all KFX files",
                        "priority": 1,
                        "action": "./bin/kfx-epub.sh",
                        "params": "convert",
                        "exitmenu": True,
                    },
                    {"name": "Books", "priority": 2, "items": book_items},
                    {
                        "name": "Settings",
                        "priority": 3,
                        "items": [
                            {"name": "Use EPUB 3 (default)", "priority": 1,
                             "action": "./bin/kfx-epub.sh", "params": "set-epub3", "exitmenu": False},
                            {"name": "Use EPUB 2 (compatibility)", "priority": 2,
                             "action": "./bin/kfx-epub.sh", "params": "set-epub2", "exitmenu": False},
                            {"name": "Preserve book cover (default)", "priority": 3,
                             "action": "./bin/kfx-epub.sh", "params": "disable-force-cover", "exitmenu": False},
                            {"name": "Always add a cover page", "priority": 4,
                             "action": "./bin/kfx-epub.sh", "params": "enable-force-cover", "exitmenu": False},
                        ],
                    },
                ],
            }
        ]
    }
    menu_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".kfx-epub-menu.", dir=menu_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as menu_file:
            json.dump(menu, menu_file, ensure_ascii=False, indent=2)
            menu_file.write("\n")
        os.replace(temporary, menu_path)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
        raise
    return len(books)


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


def format_duration(seconds: float) -> str:
    """Format a duration compactly enough for the Kindle status overlay."""
    total_seconds = max(0, int(round(seconds)))
    hours, remainder = divmod(total_seconds, 60 * 60)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def conversion_options() -> dict[str, bool]:
    """Read options selected by the shell-based KUAL settings menu."""
    return {
        "epub2_desired": os.environ.get("KFX_EPUB_EPUB2_DESIRED") == "1",
        "force_cover": os.environ.get("KFX_EPUB_FORCE_COVER") == "1",
    }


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
    kfx_drm_error, yj_book = kfx_converter()
    try:
        book = yj_book(str(source))
        update_status(
            f"{label}\nKFX to EPUB: {progress}\nConverting text, layout, and images..."
        )
        epub_data = book.convert_to_epub(**conversion_options())
    except kfx_drm_error as exc:
        raise DRMProtectedError from exc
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


def run(source_dir: Path, source_file: Path | None = None) -> int:
    source_dir.mkdir(parents=True, exist_ok=True)
    if source_file is None:
        update_status("KFX to EPUB\nScanning /mnt/us/dedrm for KFX files...")

        def scan_progress(index: int, total: int, path: Path) -> None:
            LOG.info("SCAN %d/%d %s", index, total, path.name)
            # FBInk refreshes are deliberately less frequent than logging so
            # a directory with many files remains quick to scan.
            if index == 1 or index == total or index % 10 == 0:
                update_status(
                    f"Scanning source folder\nKFX to EPUB: Checking {index} of {total}\n"
                    f"{status_label(path.name)}"
                )

        files = kfx_zip_files(source_dir, scan_progress)
    else:
        source_root = source_dir.resolve()
        selected = source_file.resolve()
        if selected.parent != source_root or not selected.name.lower().endswith(".kfx-zip"):
            raise InputError("selected file must be a KFX-ZIP in the source folder")
        if not selected.is_file():
            raise InputError("selected KFX-ZIP no longer exists")
        files = [selected]
    if not files:
        LOG.info("No .kfx-zip files in %s", source_dir)
        update_status(f"KFX to EPUB: no KFX-ZIP files in {source_dir}")
        return 0

    counts = {"converted": 0, "skipped": 0, "failed": 0}
    conversion_times: list[str] = []
    update_status(f"KFX to EPUB: {len(files)} file(s) found")
    with run_lock(source_dir):
        for index, source in enumerate(files, start=1):
            progress = f"File {index} of {len(files)}"
            started_at = time.monotonic()
            try:
                outcome = convert_one(source, progress)
                counts[outcome] += 1
                if outcome == "converted":
                    duration = format_duration(time.monotonic() - started_at)
                    conversion_times.append(duration)
                    LOG.info("TIME %s converted in %s", source.name, duration)
            except DRMProtectedError:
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
        + (
            "\nConversion times (file order): " + ", ".join(conversion_times)
            if conversion_times
            else ""
        )
    )
    return 1 if counts["failed"] else 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["convert", "convert-file", "refresh-menu"])
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--source-file", type=Path)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--status", type=Path)
    parser.add_argument("--menu", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    global STATUS_PATH
    args = parse_args(sys.argv[1:] if argv is None else argv)
    STATUS_PATH = args.status
    configure_logging(args.log)
    try:
        if args.command == "refresh-menu":
            if args.menu is None:
                raise RuntimeError("missing --menu for refresh-menu")
            count = write_book_menu(args.source_dir, args.menu)
            LOG.info("Refreshed book menu: %d KFX-ZIP file(s)", count)
            update_status(f"Books list refreshed\n{count} KFX-ZIP file(s) found")
            return 0
        if args.command == "convert-file" and args.source_file is None:
            raise RuntimeError("missing --source-file for convert-file")
        return run(args.source_dir, args.source_file)
    except (InputError, RuntimeError) as exc:
        LOG.error("FAILED: %s", exc)
        update_status(f"KFX to EPUB failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
