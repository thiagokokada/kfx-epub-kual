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

show_status() {
    [ -s "$STATUS_FILE" ] || return 0
    message=$(tr '\n' ' ' < "$STATUS_FILE")
    [ -n "$message" ] || return 0
    # eips is present on jailbroken Kindle firmware.  Keep KUAL visible and
    # write just one short status line instead of clearing the whole screen.
    if command -v eips >/dev/null 2>&1; then
        eips 0 0 "$message" >/dev/null 2>&1 || true
    fi
}

printf '%s\n' 'KFX to EPUB: starting...' > "$STATUS_FILE"
show_status
if KFX_EPUB_EIPS=1 "$RUNTIME_DIR/lib/ld-musl-armhf.so.1" \
    --library-path "$RUNTIME_DIR/lib" \
    "$RUNTIME_DIR/bin/python3" "$APP_DIR/kfx_epub.py" \
    --source-dir "$SOURCE_DIR" \
    --log "$DATA_DIR/kfx-epub.log" \
    --status "$STATUS_FILE" \
    "$@" >> "$DATA_DIR/kfx-epub.stdout.log" 2>&1; then
    exit_code=0
else
    exit_code=$?
fi
if [ "$exit_code" -ne 0 ] && [ "$(cat "$STATUS_FILE" 2>/dev/null || true)" = 'KFX to EPUB: starting...' ]; then
    printf '%s\n' "KFX to EPUB failed (exit $exit_code); see kfx-epub.stdout.log" > "$STATUS_FILE"
fi
show_status
exit "$exit_code"
