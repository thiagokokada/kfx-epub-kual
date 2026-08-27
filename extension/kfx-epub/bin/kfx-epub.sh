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
SETTINGS_DIR='/mnt/us/kfx-epub'
SETTINGS_FILE="$SETTINGS_DIR/settings.conf"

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

load_settings() {
    EPUB2_DESIRED=0
    FORCE_COVER=0
    [ -r "$SETTINGS_FILE" ] || return 0
    while IFS='=' read -r setting_name setting_value; do
        case "$setting_name:$setting_value" in
            EPUB_VERSION:2) EPUB2_DESIRED=1 ;;
            EPUB_VERSION:3) EPUB2_DESIRED=0 ;;
            FORCE_COVER:1) FORCE_COVER=1 ;;
            FORCE_COVER:0) FORCE_COVER=0 ;;
        esac
    done < "$SETTINGS_FILE"
}

save_settings() {
    mkdir -p "$SETTINGS_DIR"
    settings_tmp="$SETTINGS_DIR/.settings.conf.$$"
    umask 077
    {
        printf 'EPUB_VERSION=%s\n' "$1"
        printf 'FORCE_COVER=%s\n' "$2"
    } > "$settings_tmp"
    mv "$settings_tmp" "$SETTINGS_FILE"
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

# These KUAL settings actions only execute shell code. Python is started later,
# when a conversion actually needs it.
case "$1" in
    set-epub3|set-epub2|enable-force-cover|disable-force-cover)
        load_settings
        case "$1" in
            set-epub3) EPUB2_DESIRED=0 ;;
            set-epub2) EPUB2_DESIRED=1 ;;
            enable-force-cover) FORCE_COVER=1 ;;
            disable-force-cover) FORCE_COVER=0 ;;
        esac
        if [ "$EPUB2_DESIRED" = 1 ]; then epub_version=2; else epub_version=3; fi
        save_settings "$epub_version" "$FORCE_COVER"
        if [ "$FORCE_COVER" = 1 ]; then cover_setting='add a cover page'; else cover_setting='preserve the book cover'; fi
        printf 'KFX to EPUB settings saved\nEPUB %s; %s\n' "$epub_version" "$cover_setting" > "$STATUS_FILE"
        show_status
        exit 0
        ;;
esac

load_settings
export KFX_EPUB_EPUB2_DESIRED="$EPUB2_DESIRED"
export KFX_EPUB_FORCE_COVER="$FORCE_COVER"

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
