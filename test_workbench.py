import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from release_builder import build, PublishError
from paired_timings import read_pairs


class Workbench(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "stage"
        self.destination = Path(temp.name) / "out"
        self.folder = self.source / "Example"
        self.folder.mkdir(parents=True)
        (self.folder / "demo.txt").write_bytes(b"Sample")

    def bundle(self):
        return build(self.source, self.destination, approved=["Example"])

    def test_review(self):
        bundle = self.bundle()
        with tarfile.open(bundle) as archive:
            self.assertEqual(archive.getnames(), ["payload/Example", "payload/Example/demo.txt", "manifest.json"])
            files = json.load(archive.extractfile("manifest.json"))["files"]
            self.assertEqual(files, {"Example/demo.txt": [6, hashlib.sha256(b"Sample").hexdigest()]})
        with self.assertRaises(FileExistsError):
            self.bundle()

    def test_missing_folder_leaves_existing_release(self):
        old = self.bundle()
        original = old.read_bytes()
        self.folder.rename(self.source / "Unexpected")
        with self.assertRaises(PublishError):
            self.bundle()
        self.assertEqual([old], list(self.destination.iterdir()))
        self.assertEqual(old.read_bytes(), original)

    def test_rejects_extra_folder(self):
        (self.source / "Extra").mkdir()
        with self.assertRaises(PublishError):
            self.bundle()

    def test_rejects_shortcut(self):
        (self.folder / "shortcut.lnk").touch()
        with self.assertRaises(PublishError):
            self.bundle()

    def test_rejects_nested_output(self):
        with self.assertRaises(PublishError):
            build(self.source, self.folder, approved=["Example"])

    def test_duplicate_folder(self):
        with self.assertRaises(PublishError):
            build(self.source, self.destination, approved=["Example", "example"])

    def test_data(self):
        with Path(__file__).with_name("sample.csv").open() as sample:
            pairs = read_pairs(sample)
        self.assertEqual(len(pairs), 13)
        self.assertAlmostEqual(sum(pairs[1]["A"]), 4017.18)
        self.assertAlmostEqual(sum(pairs[1]["B"]), 375.96)

    def test_bad_pair(self):
        for bad in ("1,A,2,3\n", "1,A,2,3\n1,A,1,3\n", "1,A,-1,1\n1,B,0,1\n",
                    "1,A,0,nan\n1,B,0,1\n", "1,A,1,3,x\n1,B,0,1\n"):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                read_pairs(io.StringIO("pair,side,wait_ms,body_ms\n" + bad))


if __name__ == "__main__":
    unittest.main()
