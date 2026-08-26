# Imported KFX library

`kfxlib/` is copied verbatim from the KFX Input mirror at commit
`44db6b6ee8c0094a98c33770575a9070ddb90fda` using
`scripts/vendor-kfxlib.sh`. It deliberately omits the surrounding Calibre
plugin UI and its PyQt dependency.

No local patches are applied to `kfxlib`; Kindle-specific behavior lives in
`kfx_epub.py`.
