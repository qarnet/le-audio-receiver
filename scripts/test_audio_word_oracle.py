"""Hand-derived arithmetic and public expected-file regression controls."""

from fractions import Fraction
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from audio_word_oracle import nearest, predict, scaled
from lc3_reference import CorpusError, sha256


def block(frames, *, ppm=0, volume=255, muted=False):
    return {"frames": frames, "ppm": ppm, "volume": volume, "muted": muted}


class WordOracle(unittest.TestCase):
    def test_signed_volume_truncates_and_interpolation_rounds_away(self):
        self.assertEqual(scaled(-1, 128, False), 0)
        self.assertEqual(scaled(-255, 128, False), -128)
        self.assertEqual(scaled(255, 128, False), 128)
        self.assertEqual(nearest(Fraction(-1, 2)), -1)
        self.assertEqual(nearest(Fraction(1, 2)), 1)
        self.assertEqual(scaled(32767, 255, True), 0)

    def test_volume_before_asrc_preserves_boundary_history(self):
        signal = [(100, -100), (50, -50), (100, -100), (50, -50)]
        output, rows = predict(signal, [block(2), block(2, muted=True)], 4, 8)
        self.assertEqual(
            output,
            [(100, -100), (75, -75), (50, -50), (25, -25), (0, 0), (0, 0), (0, 0)],
        )
        self.assertEqual([row["output_frames"] for row in rows], [3, 4])

    def test_partition_invariance_and_distinct_channels(self):
        signal = [(i * 17 - 1000, 1234 - i * 13) for i in range(960)]
        one, _ = predict(signal, [block(480), block(480)], 48000, 47619)
        many, _ = predict(signal, [block(120)] * 8, 48000, 47619)
        self.assertEqual(one, many)
        self.assertTrue(any(left != right for left, right in one))

    def test_missing_extra_invalid_and_unknown_history_rejected(self):
        for blocks in (
            [block(1)],
            [block(3)],
            [block(2, ppm=3001)],
            [block(2, volume=256)],
            [{**block(2), "muted": 1}],
            [{**block(2), "DUT_phase": 0}],
        ):
            with self.subTest(blocks=blocks), self.assertRaises(CorpusError):
                predict([(1, 2), (3, 4)], blocks, 48000, 47619)

    def test_public_cli_exact_words_identity_and_evidence_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = struct.pack("<8h", -255, 255, -1, 1, 0, 0, 32767, -32768)
            (root / "input.pcm").write_bytes(raw)
            job = {
                "schema_version": 1,
                "input_kind": "authored_pcm",
                "input_sha256": sha256(raw),
                "input_rate": 48000,
                "output_rate": 48000,
                "blocks": [block(2, volume=128), block(2, muted=True)],
            }
            history = root / "history.json"
            history.write_text(json.dumps(job))
            command = [
                sys.executable,
                str(Path(__file__).with_name("audio_word_oracle.py")),
                "--input",
                str(root / "input.pcm"),
                "--history",
                str(history),
                "--output",
                str(root / "expected"),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = (root / "expected/expected.pcm").read_bytes()
            self.assertEqual(expected, struct.pack("<8h", -128, 128, 0, 0, 0, 0, 0, 0))
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((root / "expected/expected.pcm").read_bytes(), expected)
            job["input_sha256"] = "0" * 64
            history.write_text(json.dumps(job))
            result = subprocess.run(
                command[:-1] + [str(root / "invalid")],
                capture_output=True,
                text=True,
                timeout=5,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
