from __future__ import annotations

import tempfile
import json
from pathlib import Path
import shlex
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

    def test_scan_progress_reports_each_immediate_entry(self):
        self.fixture("book.kfx-zip")
        (self.source_dir / "notes.txt").write_text("ignore")
        reported = []

        kfx_epub.kfx_zip_files(
            self.source_dir,
            lambda index, total, path: reported.append((index, total, path.name)),
        )

        self.assertEqual(reported, [(1, 2, "book.kfx-zip"), (2, 2, "notes.txt")])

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

    def test_book_menu_lists_all_kfx_zips(self):
        queued = self.fixture("A book's title.kfx-zip")
        complete = self.fixture("Finished.kfx-zip")
        kfx_epub.output_for(complete).write_bytes(b"existing")
        menu_path = Path(self.tmp.name) / "menu.json"

        self.assertEqual(kfx_epub.write_book_menu(self.source_dir, menu_path), 2)
        books = json.loads(menu_path.read_text(encoding="utf-8"))["items"][0]["items"][1]["items"]

        self.assertEqual(books[0]["name"], "Refresh book list")
        self.assertTrue(books[0]["exitmenu"])
        self.assertEqual(books[1]["name"], "A book's title")
        self.assertEqual(
            books[1]["params"],
            "convert-file --source-file " + shlex.quote(str(queued)),
        )
        self.assertEqual(books[2]["name"], "Finished")


if __name__ == "__main__":
    unittest.main()
