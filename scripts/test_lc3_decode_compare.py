"""Public file/CLI regression checks for independent decoder scoring."""

import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from lc3_reference import pcm_wav

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests/fixtures/lc3_reference"


class DecodeCompareCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        manifest = json.loads((CORPUS / "reference-index.json").read_text())
        case = next(
            c
            for c in manifest["cases"]
            if c["source_id"] == "syn.impulse_480samples_at" and c["profile"] == "10ms"
        )
        mono = pcm_wav((CORPUS / case["pcm_full"]["path"]).read_bytes())["pcm"]
        self.stereo = b"".join(mono[i : i + 2] * 2 for i in range(0, len(mono), 2))

    def run_pcm(self, raw, output="result", source="syn.impulse_480samples_at"):
        path = self.path / "input.pcm"
        path.write_bytes(raw)
        return subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/lc3_decode_compare.py"),
                "--root",
                str(CORPUS),
                "--check-pcm",
                str(path),
                "--source",
                source,
                "--profile",
                "10ms",
                "--output",
                str(self.path / output),
            ],
            capture_output=True,
            timeout=30,
        )

    def test_exact_full_block_pcm_and_existing_result_preservation(self):
        self.assertEqual(self.run_pcm(self.stereo).returncode, 0)
        result = self.path / "result/result.json"
        before = result.read_bytes()
        report = json.loads(before)
        self.assertTrue(report["passed"])
        self.assertEqual(report["execution"], "analysis_only")
        self.assertTrue(report["cases"][0]["zero_error"])
        self.assertNotEqual(self.run_pcm(self.stereo).returncode, 0)
        self.assertEqual(result.read_bytes(), before)

    def test_reference_word_corruption_fails_mad(self):
        raw = bytearray(self.stereo)
        struct.pack_into("<hh", raw, 0, 100, 100)
        self.assertNotEqual(self.run_pcm(raw).returncode, 0)
        row = json.loads((self.path / "result/result.json").read_text())["cases"][0]
        self.assertFalse(row["passed"])
        self.assertGreaterEqual(row["max_abs_error"], 100)

    def test_one_sample_shift_is_not_fitted_away(self):
        raw = b"\x00" * 4 + self.stereo[:-4]
        self.assertNotEqual(self.run_pcm(raw).returncode, 0)
        self.assertFalse(
            json.loads((self.path / "result/result.json").read_text())["passed"]
        )

    def test_truncation_and_extra_word_fail_geometry(self):
        for i, raw in enumerate((self.stereo[:-4], self.stereo + b"\x00" * 4)):
            with self.subTest(i=i):
                result = self.run_pcm(raw, output=f"result{i}")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"extent mismatch", result.stderr)

    def test_one_channel_difference_fails_routing(self):
        raw = bytearray(self.stereo)
        raw[2:4] = struct.pack("<h", 1)
        result = self.run_pcm(raw)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"channel duplication failed", result.stderr)

    def test_unknown_source_fails_before_output_creation(self):
        result = self.run_pcm(self.stereo, source="missing")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.path / "result").exists())


if __name__ == "__main__":
    unittest.main()
