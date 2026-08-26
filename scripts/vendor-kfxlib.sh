#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "usage: $0 /path/to/calibre-kfx-input" >&2
    exit 2
fi

source_dir=$1
target_dir=extension/kfx-epub/app/kfxlib
expected_commit=44db6b6ee8c0094a98c33770575a9070ddb90fda

if [ ! -d "$source_dir/kfxlib" ]; then
    echo "missing kfxlib in $source_dir" >&2
    exit 2
fi

if [ -d "$source_dir/.git" ]; then
    actual_commit=$(git -C "$source_dir" rev-parse HEAD)
    if [ "$actual_commit" != "$expected_commit" ]; then
        echo "expected $expected_commit, got $actual_commit" >&2
        exit 2
    fi
fi

rm -rf "$target_dir"
mkdir -p "$(dirname "$target_dir")"
cp -a "$source_dir/kfxlib" "$target_dir"
cp "$source_dir/LICENSE" extension/kfx-epub/LICENSES/calibre-kfx-input-GPL-3.0.txt
printf '%s\n' "$expected_commit" > extension/kfx-epub/app/kfxlib.UPSTREAM_REVISION
