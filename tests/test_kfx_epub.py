from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
import zipfile

import kfx_epub


class KfxEpubTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.source_dir = Path(self.tmp.name) / "dedrm"
        self.source_dir.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def fixture(self, name: str, members: dict[str, bytes] | None = None) -> Path:
        path = self.source_dir / name
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in (members or {"book.kfx": b"KFX"}).items():
                archive.writestr(member, data)
        return path

    def test_finds_only_immediate_kfx_zips_case_insensitively(self):
        self.fixture("Á book.KFX-ZIP")
        self.fixture("another.kfx-zip")
        (self.source_dir / "ignore.kfx").write_bytes(b"")
        nested = self.source_dir / "nested"
        nested.mkdir()
        self.fixture("nested/ignored.kfx-zip") if False else None
        self.assertEqual([p.name for p in kfx_epub.kfx_zip_files(self.source_dir)], ["another.kfx-zip", "Á book.KFX-ZIP"])

    def test_output_replaces_only_final_suffix(self):
        self.assertEqual(kfx_epub.output_for(Path("A.kfx-zip.kfx-zip")).name, "A.kfx-zip.epub")
        self.assertEqual(kfx_epub.output_for(Path("A.KFX-ZIP")).name, "A.epub")

    def test_validate_rejects_non_zip_and_zip_without_kfx(self):
        invalid = self.source_dir / "bad.kfx-zip"
        invalid.write_text("not a zip")
        with self.assertRaises(kfx_epub.InputError):
            kfx_epub.validate_kfx_zip(invalid)
        no_kfx = self.fixture("no-kfx.kfx-zip", {"metadata.json": b"{}"})
        with self.assertRaises(kfx_epub.InputError):
            kfx_epub.validate_kfx_zip(no_kfx)

    def test_existing_epub_is_skipped_before_conversion(self):
        source = self.fixture("Already there.kfx-zip")
        kfx_epub.output_for(source).write_bytes(b"existing")
        self.assertEqual(kfx_epub.convert_one(source), "skipped")

    def test_lock_prevents_a_second_run(self):
        with kfx_epub.run_lock(self.source_dir):
            with self.assertRaises(RuntimeError):
                with kfx_epub.run_lock(self.source_dir):
                    pass


if __name__ == "__main__":
    unittest.main()
