# Kindle runtime payload

`flake.nix` pins NixOS 26.05 and builds the release payload with Python 3.11
from Nix's static ARMv7 hard-float package set. It does not reuse, install, or
depend on the MobileRead Python package. The resulting payload has this shape:

```
runtime/
  bin/python3
  lib/python3.11/
  lib/python3.11/site-packages/{PIL,lxml}/
  manifest.json
```

`bin/python3` and native dependencies are assembled from
`pkgsCross.armv7l-hf-multiplatform.pkgsStatic`. The app payload also includes
the pure-Python `bs4` and `soupsieve` packages. No Kindle system Python,
Python package, MobileRead package, or network access may be required.

Before release, verify that `bin/python3 -c 'import PIL, lxml'` works on a KHF
device and record CPython, Pillow, lxml, compiler, source hashes, and dynamic
dependencies in `manifest.json`.
