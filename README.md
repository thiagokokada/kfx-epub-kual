# KFX to EPUB for KUAL

An offline KUAL extension that converts DRM-free `*.kfx-zip` files produced by
DeDRM Tools into EPUB 2 files that KOReader can open.

## Install and use

1. Build a release archive with `make release`. Nix cross-compiles and embeds
   the complete Kindle ARM musl runtime; no preinstalled MobileRead package is
   used.
2. Extract the archive at the root of the Kindle USB drive, so its files end up
   in `/mnt/us/extensions/kfx-epub/`.
3. Copy DRM-free KFX-ZIP files to `/mnt/us/dedrm/`, the default DeDRM Tools
   output folder.
4. In KUAL choose **KFX to EPUB → Convert all KFX files**, or open
   **Books → Refresh book list**, then reopen KUAL and select one title. The
   Books list contains every KFX-ZIP file in the source folder; a title with
   an existing EPUB is safely skipped.

Existing EPUBs are never overwritten. The extension writes its log to
`/mnt/us/extensions/kfx-epub/data/kfx-epub.log`.

While conversion is running, the extension displays the current file and its
final converted/skipped/failed summary on the Kindle screen via FBInk. The
same latest message is saved in `/mnt/us/extensions/kfx-epub/data/status.txt`.

## Development

Run `./scripts/vendor-kfxlib.sh /path/to/calibre-kfx-input` to import the
pinned upstream KFX library, then use `make test`. `make release` builds the
ARMv7 runtime through Nix and creates a USB-root archive in `dist/`.

To build and install directly over SSH, run `make deploy`. It connects to the
host specified by `KINDLE_HOST`, for example `make deploy
KINDLE_HOST=root@kindle.local`. Deployment verifies the archive, then replaces
only `/mnt/us/extensions/kfx-epub/`.

## Releases

`VERSION` is the single source of truth for the extension and archive version.
For a release, update it using [semantic versioning](https://semver.org/), run
`make test`, commit the change, tag that commit as `v<version>`, then run
`make release`. This produces both `dist/kfx-epub-kual-<version>.zip` and the
stable `dist/kfx-epub-kual.zip` used by `make deploy`.

The device runtime is intentionally self-contained: `bin/kfx-epub.sh` invokes
only `runtime/bin/python3`, never `python` from the Kindle environment. The Nix
flake uses an ARMv7 musl runtime and bundles its loader and shared libraries
alongside CPython, lxml, and Pillow.

## Licensing

The extension is GPL-3.0-or-later because it incorporates the GPL-3.0
calibre-kfx-input `kfxlib`. See `extension/kfx-epub/LICENSES/` and
`THIRD_PARTY.md`.
