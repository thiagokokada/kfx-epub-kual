{
  description = "Self-contained ARMv7 KFX-ZIP to EPUB KUAL extension";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      hostPkgs = import nixpkgs { inherit system; };
      # A musl-linked runtime is self-contained once its loader and shared
      # libraries are shipped alongside it.  Do not use pkgsStatic here:
      # CPython's extension loader needs dlopen() for lxml and Pillow.
      targetPkgs = import nixpkgs {
        localSystem = system;
        crossSystem = { config = "armv7l-unknown-linux-musleabihf"; };
      };
      python = targetPkgs.python311;
      lxml = targetPkgs.python311Packages.lxml;
      # KFX conversion only uses Pillow for the embedded JPEG/PNG resources.
      # Avoid Pillow's optional display, colour-management, AVIF, TIFF, WebP,
      # JPEG-2000, and image-quantisation stacks; in particular this removes
      # the otherwise unused X11/libxcb dependency chain.
      pillow = targetPkgs.python311Packages.pillow.overridePythonAttrs (_: {
        buildInputs = [ targetPkgs.libjpeg targetPkgs.zlib ];
        preConfigure = ''
          substituteInPlace setup.py \
            --replace-fail 'ZLIB_ROOT = None' \
            'ZLIB_ROOT = ("${targetPkgs.zlib}/lib", "${targetPkgs.zlib.dev}/include")'
        '';
      });
      pythonLib = "lib/python3.11";
      sitePackages = "${pythonLib}/site-packages";
      version = hostPkgs.lib.removeSuffix "\n" (builtins.readFile ./VERSION);
      runtimeClosure = hostPkgs.closureInfo {
        rootPaths = [ python lxml pillow ];
      };
    in {
      packages.${system} = {
      kfx-epub-runtime = hostPkgs.runCommand "kfx-epub-runtime-armv7" {
      } ''
        mkdir -p $out/bin $out/lib/python3.11
        cp ${python}/bin/python3.11 $out/bin/python3
        cp -a ${python}/${pythonLib}/. $out/lib/python3.11/
        # cp -a preserves Nix store permissions.  Keep Python's generated
        # sitecustomize/sysconfig files, but make the copied tree writable so
        # its site-packages directory can receive our bundled modules.
        chmod -R u+w $out/${pythonLib}
        # Remove unused Python dependencies to reduce package size.
        rm -rf \
          $out/${pythonLib}/ensurepip \
          $out/${pythonLib}/idlelib \
          $out/${pythonLib}/lib2to3 \
          $out/${pythonLib}/pydoc_data \
          $out/${pythonLib}/test \
          $out/${pythonLib}/tkinter \
          $out/${pythonLib}/turtledemo \
          $out/${pythonLib}/venv
        find $out/${pythonLib} -type d -name __pycache__ -prune -exec rm -rf {} +
        rm -f \
          $out/${pythonLib}/lib-dynload/_curses*.so \
          $out/${pythonLib}/lib-dynload/_test*.so \
          $out/${pythonLib}/lib-dynload/_tkinter*.so
        cp -a ${lxml}/${sitePackages}/lxml $out/${sitePackages}/
        cp -a ${pillow}/${sitePackages}/PIL $out/${sitePackages}/

        # Keep every target shared object required by CPython, lxml, and
        # Pillow in one private directory.  The patched absolute paths are
        # correct for the KUAL installation location, independent of the
        # Kindle's system libc and Python installation.
        while IFS= read -r library; do
          if [ -L "$library" ]; then
            ln -sf "$(readlink "$library")" "$out/lib/$(basename "$library")"
          else
            cp -f --no-preserve=mode "$library" $out/lib/
          fi
        done < <(find $(cat ${runtimeClosure}/store-paths) \
          \( -type f -o -type l \) \( -name '*.so' -o -name '*.so.*' \) | sort -u)

        # musl's dynamic linker is the libc binary; Nix provides the usual
        # ld-musl-armhf.so.1 name as a symlink, which the file-only copy above
        # may omit on some Nixpkgs revisions.
        test -e $out/lib/ld-musl-armhf.so.1 || ln -s libc.so $out/lib/ld-musl-armhf.so.1
      '';

        kfx-epub = hostPkgs.stdenvNoCC.mkDerivation {
        pname = "kfx-epub-kual";
        inherit version;
        src = self;
        # Compile the app with the same CPython minor version as the bundled
        # ARM runtime.  Bytecode is architecture-independent, but its magic
        # number is not compatible across Python minor versions.
        nativeBuildInputs = [ hostPkgs.python311 hostPkgs.zip ];
        # The repository Makefile's default target enters a development shell;
        # it is not the build phase for this archive derivation.
        buildPhase = ":";
        installPhase = ''
          extension=$TMPDIR/extensions/kfx-epub
          mkdir -p "$extension"
          cp -a extension/kfx-epub/. "$extension/"
          substituteInPlace "$extension/config.xml" --replace-fail '@VERSION@' '${version}'
          chmod 0755 "$extension/bin/kfx-epub.sh"
          # The Kindle cannot write bytecode into a freshly unpacked extension
          # reliably, and parsing the vendored Python modules is noticeable at
          # startup. Compile to adjacent, legacy .pyc files: unlike
          # __pycache__ entries, these are importable after the .py sources
          # have been removed. Hash-based caches are independent of ZIP
          # extraction timestamps.
          rm -rf "$extension/app/bs4/tests"
          ${hostPkgs.python311}/bin/python3.11 -m compileall -q \
            -b --invalidation-mode unchecked-hash "$extension/app"
          find "$extension/app" -type f -name '*.py' -delete
          rm -rf "$extension/runtime"
          cp -a ${self.packages.${system}.kfx-epub-runtime} "$extension/runtime"
          mkdir -p $out
          ${hostPkgs.python3}/bin/python3 scripts/make_release.py "$extension" "$out/kfx-epub-kual-${version}.zip"
        '';
      };

        default = self.packages.${system}.kfx-epub;
      };

      devShells.${system}.default = hostPkgs.mkShell {
        packages = [
          (hostPkgs.python311.withPackages (ps: [ ps.lxml ps.pillow ]))
        ];
      };
    };
}
