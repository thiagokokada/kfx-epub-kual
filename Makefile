PYTHON ?= python3
EXTENSION := extension/kfx-epub
VERSION := $(shell tr -d '\n' < VERSION)
RELEASE_VERSION := $(VERSION)-kindlehf
DIST_VERSIONED := dist/kfx-epub-kual-$(RELEASE_VERSION).zip
# Keep a stable filename for deployment scripts and users who do not care
# about versioned artifacts.
DIST := dist/kfx-epub-kual.zip
KINDLE_HOST ?=
KINDLE_EXTENSION_DIR ?= /mnt/us/extensions/kfx-epub
KINDLE_ARCHIVE ?= /mnt/us/kfx-epub-kual.zip

.PHONY: test version release deploy clean

version:
	@printf '%s\n' '$(RELEASE_VERSION)'

test:
	nix --extra-experimental-features 'nix-command flakes' develop -c sh -c \
		'PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$(EXTENSION)/app python -m unittest discover -s tests -v'

release:
	nix --extra-experimental-features 'nix-command flakes' build .#kfx-epub
	mkdir -p dist
	rm -f $(DIST_VERSIONED) $(DIST)
	cp result/kfx-epub-kual-$(VERSION).zip $(DIST_VERSIONED)
	cp $(DIST_VERSIONED) $(DIST)

# Deploy only this extension. The archive is verified before the installed
# directory is replaced, then removed from the Kindle USB storage. The book
# menu is refreshed manually from KUAL so deployment never launches Python on
# the Kindle.
deploy: release
	@test -n "$(KINDLE_HOST)" || { echo "set KINDLE_HOST, e.g. root@kindle.local" >&2; exit 2; }
	scp $(DIST) $(KINDLE_HOST):$(KINDLE_ARCHIVE)
	ssh $(KINDLE_HOST) 'set -eu; \
		stage=/mnt/us/extensions/.kfx-epub-stage; \
		rm -rf "$$stage"; mkdir -p "$$stage"; \
		if command -v unzip >/dev/null 2>&1; then unzip -q "$(KINDLE_ARCHIVE)" -d "$$stage"; else busybox unzip -q "$(KINDLE_ARCHIVE)" -d "$$stage"; fi; \
		test -x "$$stage/extensions/kfx-epub/bin/kfx-epub.sh"; \
		rm -rf "$(KINDLE_EXTENSION_DIR)"; \
		mv "$$stage/extensions/kfx-epub" "$(KINDLE_EXTENSION_DIR)"; \
		rm -rf "$$stage" "$(KINDLE_ARCHIVE)"'

clean:
	rm -rf dist
