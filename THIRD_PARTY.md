# Third-party components

| Component | Revision / version | License | Purpose |
| --- | --- | --- | --- |
| calibre-kfx-input `kfxlib` | `44db6b6ee8c0094a98c33770575a9070ddb90fda` | GPL-3.0 | KFX parsing and EPUB generation |
| CPython | 3.11.x, recorded in runtime manifest | PSF-2.0 | Bundled interpreter |
| lxml | recorded in runtime manifest | BSD-3-Clause | EPUB XML generation |
| Pillow | recorded in runtime manifest | HPND | Image handling |
| Beautiful Soup 4 | 4.12.3 | MIT | KFX Input's non-Calibre HTML parsing fallback |
| soupsieve | 2.6 | MIT | Beautiful Soup selector dependency |

The KFX library source is imported verbatim from
<https://github.com/kluyg/calibre-kfx-input> except for files documented in
`app/UPSTREAM.md`. The release must include the corresponding sources and
licenses for every bundled binary dependency.
