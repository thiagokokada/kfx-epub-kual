#!/usr/bin/env python3
"""Create a deterministic KUAL USB-root release ZIP."""
from __future__ import annotations

import pathlib
import sys
import zipfile


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: make_release.py EXTENSION_DIR OUTPUT_ZIP", file=sys.stderr)
        return 2
    extension = pathlib.Path(sys.argv[1])
    output = pathlib.Path(sys.argv[2])
    runtime = extension / "runtime" / "bin" / "python3"
    if not runtime.is_file():
        print(f"missing bundled runtime: {runtime}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(extension.rglob("*")):
            if path.is_file():
                name = pathlib.PurePosixPath("extensions") / extension.name / path.relative_to(extension)
                info = zipfile.ZipInfo(str(name), date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16
                archive.writestr(info, path.read_bytes())
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
