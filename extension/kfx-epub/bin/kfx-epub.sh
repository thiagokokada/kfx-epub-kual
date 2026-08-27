#!/bin/sh
# KUAL invokes this from the extension directory. Do not use GNU-only options:
# the Kindle shell is BusyBox.
set -eu

EXTENSION_DIR=/mnt/us/extensions/kfx-epub
RUNTIME_DIR="$EXTENSION_DIR/runtime"
APP_DIR="$EXTENSION_DIR/app"
DATA_DIR="$EXTENSION_DIR/data"
SOURCE_DIR='/mnt/us/dedrm'
STATUS_FILE="$DATA_DIR/status.txt"

show_help() {
    cat <<'EOF'
KFX to EPUB for KUAL

Usage:
  kfx-epub.sh convert

Converts every DRM-free *.kfx-zip file in /mnt/us/dedrm.
Each EPUB is written beside its source file. Existing EPUBs are not replaced.
EOF
}

case "${1:-}" in
    -h|--help|help|'')
        show_help
        exit 0
        ;;
esac

mkdir -p "$DATA_DIR" "$SOURCE_DIR"
export PYTHONHOME="$RUNTIME_DIR"
export PYTHONPATH="$APP_DIR"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$DATA_DIR/tmp"
# Keep Nix's original ELF metadata intact.  On Kindle, musl is invoked
# explicitly and resolves all extension libraries from this private runtime.
export LD_LIBRARY_PATH="$RUNTIME_DIR/lib"
mkdir -p "$TMPDIR"

# Match DeDRM's display path: FBInk draws a clean, legible overlay and does
# not clear KUAL's framebuffer.  Its eips fallback is deliberately omitted;
# the older text API cannot reliably erase or space this status display.
FBINK_BIN=
for fbink_dir in /var/tmp /mnt/us/koreader /mnt/us/libkh/bin /mnt/us/linkss/bin /mnt/us/linkfonts/bin /mnt/us/usbnet/bin; do
    if [ -x "$fbink_dir/fbink" ]; then
        FBINK_BIN="$fbink_dir/fbink"
        break
    fi
done

show_status() {
    [ -s "$STATUS_FILE" ] || return 0
    if [ -n "$FBINK_BIN" ]; then
        # Give KUAL's final update time to settle, as DeDRM does.
        usleep 150000
        # Four arguments produce four consecutive, padded lines. Empty lines
        # ensure that a shorter final status clears the prior display.
        "$FBINK_BIN" -qpm -y -5 \
            "$(sed -n '1p' "$STATUS_FILE")" \
            "$(sed -n '2p' "$STATUS_FILE")" \
            "$(sed -n '3p' "$STATUS_FILE")" \
            "$(sed -n '4p' "$STATUS_FILE")" >/dev/null 2>&1 || true
    fi
}

run_python() {
    # Run as a module so the bundled bytecode entry point is used too.
    "$RUNTIME_DIR/lib/ld-musl-armhf.so.1" \
        --library-path "$RUNTIME_DIR/lib" \
        "$RUNTIME_DIR/bin/python3" -m kfx_epub \
        --source-dir "$SOURCE_DIR" \
        --log "$DATA_DIR/kfx-epub.log" \
        --status "$STATUS_FILE" \
        --menu "$EXTENSION_DIR/menu.json" \
        "$@"
}

# This action exits KUAL before generating its menu, so it can safely show the
# same FBInk progress feedback as a conversion.
if [ "$1" = refresh-menu ]; then
    # The bundled interpreter can take a noticeable moment to start on a
    # Kindle. Show feedback before invoking it, just like conversion does.
    printf '%s\n' 'Refreshing book list...' > "$STATUS_FILE"
    show_status
    if KFX_EPUB_FBINK="$FBINK_BIN" run_python "$@" >> "$DATA_DIR/kfx-epub.stdout.log" 2>&1; then
        exit_code=0
    else
        exit_code=$?
    fi
    show_status
    exit "$exit_code"
fi

printf '%s\n' 'KFX to EPUB: starting...' > "$STATUS_FILE"
show_status
if KFX_EPUB_FBINK="$FBINK_BIN" run_python "$@" >> "$DATA_DIR/kfx-epub.stdout.log" 2>&1; then
    exit_code=0
else
    exit_code=$?
fi
if [ "$exit_code" -ne 0 ] && [ "$(cat "$STATUS_FILE" 2>/dev/null || true)" = 'KFX to EPUB: starting...' ]; then
    printf '%s\n' "KFX to EPUB failed (exit $exit_code); see kfx-epub.stdout.log" > "$STATUS_FILE"
fi
show_status
exit "$exit_code"
