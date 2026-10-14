"""Recursive seal checks across real files, reload, mutation and path boundaries."""

import tempfile
from pathlib import Path
import unittest

from lc3_evidence import seal, verify
from lc3_reference import CorpusError


class EvidenceSeal(unittest.TestCase):
    def test_nested_raw_data_verified_after_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child").mkdir()
            (root / "child/receive.bin").write_bytes(b"\x00\xff\x80")
            (root / "stdout").write_bytes(b"terminal")
            written = seal(root, {"accepted": False})
            self.assertEqual(verify(root), written)
            original = (root / "evidence-seal.json").read_bytes()
            with self.assertRaises(CorpusError):
                seal(root, {"accepted": True})
            self.assertEqual((root / "evidence-seal.json").read_bytes(), original)
            (root / "child/receive.bin").write_bytes(b"\x00\xff\x81")
            with self.assertRaises(CorpusError):
                verify(root)

    def test_extra_missing_and_symlink_evidence_rejected(self):
        for action in ("extra", "missing", "symlink"):
            with (
                self.subTest(action=action),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                (root / "data").write_bytes(b"data")
                seal(root, {})
                if action == "extra":
                    (root / "extra").write_bytes(b"extra")
                elif action == "missing":
                    (root / "data").unlink()
                else:
                    (root / "link").symlink_to(root / "data")
                with self.assertRaises(CorpusError):
                    verify(root)

    def test_directory_symlink_not_followed_or_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "link").symlink_to(root, target_is_directory=True)
            with self.assertRaises(CorpusError):
                seal(root, {})
            self.assertFalse((root / "evidence-seal.json").exists())


if __name__ == "__main__":
    unittest.main()
