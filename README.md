# KFX to EPUB for KUAL

An offline KUAL extension that converts DRM-free `*.kfx-zip` files produced by
DeDRM Tools into EPUB 3 files that KOReader can open.

## Install and use

### Before you start

This extension needs a Kindle that already has **KUAL** installed and working.
KUAL is used to start the conversion; this download does not install KUAL or
jailbreak a Kindle. You will also need a USB cable and DRM-free `.kfx-zip`
books (for example, files already created by DeDRM Tools). This tool cannot
remove DRM.

### Install from a release

1. On a computer, open the project's [Releases
   page](https://github.com/thiagokokada/kfx-epub-kual/releases) and download
   the newest `kfx-epub-kual-…-kindlehf.zip` file. Do not download the **Source
   code** ZIP files.
2. Connect the Kindle to the computer with USB. Open the Kindle drive when it
   appears in Finder or File Explorer.
3. Open the downloaded ZIP file and copy its `extensions` folder into the top
   level of the Kindle drive. If asked to merge or replace files, allow it.
   When finished, the Kindle drive should contain `extensions/kfx-epub/` — not
   `kfx-epub-kual-…/extensions/kfx-epub/`.
4. Eject the Kindle safely, unplug the USB cable, and open KUAL. You should see
   **KFX to EPUB** in its menu.

To update, repeat these steps with the newest release ZIP. Your converted books
are left untouched.

### Convert books

1. Connect the Kindle by USB again. At the top level of the Kindle drive,
   create a folder named `dedrm` if it is not already there.
2. Copy your DRM-free `.kfx-zip` files into that `dedrm` folder, then safely
   eject and unplug the Kindle.
3. In KUAL, choose **KFX to EPUB → Convert all KFX files**.
4. Wait for the completion message on the Kindle. The EPUB is saved beside its
   source file, in the `dedrm` folder. KOReader can open the resulting EPUB.

To convert just one listed book, choose **KFX to EPUB → Books → Refresh book
list**, reopen KUAL, then select that book from **Books**. Files that already
have an EPUB are skipped, so existing EPUBs are never overwritten.

### Settings

Choose **KFX to EPUB → Settings** to switch between EPUB 3 (default) and EPUB
2 compatibility mode, or to force a generated cover page. The settings are
saved on the Kindle and affect later conversions. Selecting a setting runs only
the shell wrapper; it does not start Python.

### If something does not work

- If **KFX to EPUB** is missing from KUAL, reconnect by USB and check that the
  folder is exactly `extensions/kfx-epub/` on the Kindle drive. Reinstall the
  release ZIP if necessary.
- Check that the input file ends in `.kfx-zip` and is in the Kindle's `dedrm`
  folder.
- The last progress or error message is saved in
  `extensions/kfx-epub/data/status.txt`; a more detailed log is in
  `extensions/kfx-epub/data/kfx-epub.log`. After a batch finishes, the status
  also lists each converted book's duration in file order.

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
