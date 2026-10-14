"""Fresh authored word windows and immutable fixture publication controls."""

import json
from pathlib import Path
import tempfile
import unittest

from audio_words_fixture import generate, stimulus
from i2s_words import match_words
from lc3_reference import CorpusError


class WordFixture(unittest.TestCase):
    def test_nonce_challenge_changes_words_without_loud_excitation(self):
        first = stimulus("0123456789abcdef0123456789abcdef")
        second = stimulus("fedcba9876543210fedcba9876543210")
        self.assertNotEqual(first, second)
        self.assertTrue(all(abs(v) <= 1024 for frame in first + second for v in frame))
        self.assertTrue(any(left != right for left, right in first))

    def test_real_fixture_window_matches_once_and_wrong_epoch_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record = generate(root / "fixture", "0123456789abcdef0123456789abcdef")
            first = (root / "fixture/epoch-0.wire_expected.pcm").read_bytes()
            second = (root / "fixture/epoch-1.wire_expected.pcm").read_bytes()
            # An interior wire window contains nonce-specific authored content,
            # not an initial or final repeated-silence marker.
            start = record["epochs"][0]["startup_frames"] + 1000
            window = first[start * 4 : (start + 4000) * 4]
            self.assertEqual(match_words(first, window)["expected_start_frame"], start)
            with self.assertRaises(CorpusError):
                match_words(second, window)
            manifest = (root / "fixture/fixture.json").read_bytes()
            with self.assertRaises(FileExistsError):
                generate(root / "fixture", "fedcba9876543210fedcba9876543210")
            self.assertEqual((root / "fixture/fixture.json").read_bytes(), manifest)
            self.assertEqual(json.loads(manifest), record)

    def test_invalid_nonce_cannot_publish_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "fixture"
            with self.assertRaises(CorpusError):
                generate(output, "not-a-nonce")
            self.assertFalse(output.exists())

    def test_360_history_has_exact_input_extent_and_authored_onset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            record = generate(
                root / "fixture", "0123456789abcdef0123456789abcdef", frames=360
            )
            raw = (root / "fixture/epoch-0.input.pcm").read_bytes()
            expected = (root / "fixture/epoch-0.expected.pcm").read_bytes()
            self.assertEqual(len(raw) // 4, record["epochs"][0]["input_frames"])
            self.assertEqual(len(expected) // 4, record["epochs"][0]["expected_frames"])
            self.assertEqual(expected[:4], raw[:4])
            self.assertEqual(
                match_words(expected, expected[: 4000 * 4])["expected_start_frame"], 0
            )
            with self.assertRaises(CorpusError):
                generate(root / "bad", "0123456789abcdef0123456789abcdef", frames=240)
            self.assertFalse((root / "bad").exists())


if __name__ == "__main__":
    unittest.main()
