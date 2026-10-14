"""Authored I2S waveforms through original capture archive and public CLI."""

import json
import shutil
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

from i2s_words import decode, load_archive, match_words, match_active_words
from lc3_reference import CorpusError


def waveform(values, *, leading_ws=False):
    raw = bytearray([2] * 3)  # partial right slot before first left boundary
    previous_lsb = 0
    for i, value in enumerate([*values, 0]):
        select = (i % 2) << 1
        bits = [previous_lsb] + [(value >> bit) & 1 for bit in range(15, 0, -1)]
        for j, bit in enumerate(bits):
            low = select | (bit << 2)
            before = ((select ^ 2) | (bit << 2)) if leading_ws and j == 0 else low
            raw.extend([before, before, low | 1, low | 1])
        previous_lsb = value & 1
    return bytes(raw)


def archive(path, raw, *, chunks=None, extra=None):
    with zipfile.ZipFile(path, "w") as output:
        output.writestr("version", "2")
        output.writestr(
            "metadata",
            "[global]\nsigrok version=0.6.0\n[device 1]\ncapturefile=logic-1\nunitsize=1\ntotal probes=8\nsamplerate=12 MHz\n",
        )
        for name, data in chunks or [("logic-1-1", raw)]:
            output.writestr(name, data)
        if extra:
            output.writestr(*extra)


class I2SWords(unittest.TestCase):
    values = [-32768, 32767, -12345, 23456, 0, 1, -1, -2]

    def test_signed_words_delay_channel_order_and_silence(self):
        for values in (self.values, [0] * 8):
            pcm, report = decode(waveform(values))
            self.assertEqual(struct.unpack("<8h", pcm), tuple(values))
            self.assertEqual(report["frames"], 4)
            self.assertEqual(report["complete_halfwords_checked"], 8)

    def test_standard_leading_edge_word_select(self):
        pcm, _ = decode(waveform(self.values, leading_ws=True))
        self.assertEqual(struct.unpack("<8h", pcm), tuple(self.values))

    def test_explicit_idle_start_keeps_unqualified_prefix_separate(self):
        prefix = bytes([0] * 20 + [2, 2, 3, 3, 2, 2, 3, 3])
        raw = prefix + waveform(self.values)[3:]
        with self.assertRaises(CorpusError):
            decode(raw)
        pcm, report = decode(raw, startup_from_idle=True)
        self.assertEqual(struct.unpack("<8h", pcm), tuple(self.values))
        self.assertEqual(report["startup_prefix"]["clock_rises"], 2)
        self.assertFalse(report["startup_prefix"]["full_startup_word_verified"])
        bad = raw[:100] + raw[104:]
        with self.assertRaises(CorpusError):
            decode(bad, startup_from_idle=True)
        nonzero = bytearray(raw)
        nonzero[22] |= 4
        with self.assertRaises(CorpusError):
            decode(bytes(nonzero), startup_from_idle=True)

    def test_capture_edges_excluded_not_interior_defects(self):
        raw = waveform(self.values)
        pcm, report = decode(raw[10:-10])
        self.assertEqual(struct.unpack("<6h", pcm), tuple(self.values[2:]))
        self.assertEqual(report["unpaired_prefix_words"], 1)
        # Delete an entire interior clock pulse, not only redundant oversamples.
        with self.assertRaises(CorpusError):
            decode(raw[:100] + raw[104:])
        with self.assertRaises(CorpusError):
            decode(raw[:100] + raw[100:104] + raw[100:])

    def test_flat_swapped_and_overlapping_channels_fail(self):
        with self.assertRaises(CorpusError):
            decode(bytes(1000))
        with self.assertRaises(CorpusError):
            decode(waveform(self.values), bclk=1, ws=0)
        with self.assertRaises(CorpusError):
            decode(waveform(self.values), bclk=0, ws=0)

    def test_actual_archive_and_cli_preserve_existing_output(self):
        raw = waveform(self.values)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture = root / "capture.sr"
            archive(capture, raw)
            loaded, _ = load_archive(capture, len(raw))
            self.assertEqual(loaded, raw)
            command = [
                sys.executable,
                str(Path(__file__).with_name("i2s_words.py")),
                "--capture",
                str(capture),
                "--samples",
                str(len(raw)),
                "--output",
                str(root / "words"),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / "words/words.pcm").read_bytes(),
                struct.pack("<8h", *self.values),
            )
            before = (root / "words/words.json").read_bytes()
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((root / "words/words.json").read_bytes(), before)
            self.assertEqual(json.loads(before)["frames"], 4)

    def test_chunk_inventory_extent_and_unknown_members_fail(self):
        raw = waveform(self.values)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.sr"
            for chunks, extra in (
                ([("logic-1-2", raw)], None),
                ([("logic-1-2", raw[:20]), ("logic-1-1", raw[20:])], None),
                ([("logic-1-1", raw[:20]), ("logic-1-3", raw[20:])], None),
                (None, ("../outside", b"untrusted")),
            ):
                with self.subTest(chunks=chunks, extra=extra):
                    archive(path, raw, chunks=chunks, extra=extra)
                    with self.assertRaises(CorpusError):
                        load_archive(path, len(raw))
            archive(path, raw[:-1])
            with self.assertRaises(CorpusError):
                load_archive(path, len(raw))

    def test_exact_encoded_window_and_valid_geometry_content_controls(self):
        expected = struct.pack("<12h", 101, -102, *self.values, 103, -104)
        pcm, _ = decode(waveform(self.values))
        self.assertEqual(match_words(expected, pcm)["expected_start_frame"], 1)
        variants = [
            self.values[2:] + self.values[:2],
            [
                value
                for left, right in zip(self.values[::2], self.values[1::2])
                for value in (right, left)
            ],
            self.values[:2] + self.values[:2] + self.values[4:],
        ]
        for i in range(len(self.values)):
            changed = self.values.copy()
            changed[i] = changed[i] + 1 if changed[i] < 32767 else changed[i] - 1
            variants.append(changed)
        for values in variants:
            altered, _ = decode(waveform(values))
            with self.subTest(values=values), self.assertRaises(CorpusError):
                match_words(expected, altered)
        with self.assertRaises(CorpusError):
            match_words(bytes(64), bytes(16))

    def test_authored_onset_exact_and_startup_extent_separate(self):
        values = [257, -263, 74, 86, 95, -100, 123, -127]
        expected = struct.pack("<8h", *values)
        captured = bytes(28) + expected
        report = match_active_words(expected, captured)
        self.assertEqual(report["observed_leading_zero_frames"], 7)
        self.assertFalse(report["startup_extent_qualified"])
        with self.assertRaises(CorpusError):
            match_active_words(expected, captured[:28] + expected[4:])
        with self.assertRaises(CorpusError):
            match_active_words(expected, bytes(64))
        with self.assertRaises(CorpusError):
            match_active_words(bytes(4) + expected, captured)


def sigrok_crosscheck():
    """Explicit installed-tool check; not a default CI dependency or silent skip."""
    tool = shutil.which("sigrok-cli")
    if tool is None:
        raise RuntimeError("sigrok-cli required for explicit archive cross-check")
    values = I2SWords.values
    raw = waveform(values)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "capture.bin").write_bytes(raw)
        result = subprocess.run(
            [
                tool,
                "--input-file",
                str(root / "capture.bin"),
                "--input-format",
                "binary:numchannels=8:samplerate=12000000",
                "--output-format",
                "srzip",
                "--output-file",
                str(root / "capture.sr"),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode or result.stderr:
            raise RuntimeError(
                "real sigrok archive emission failed: " + result.stdout + result.stderr
            )
        loaded, metadata = load_archive(root / "capture.sr", len(raw))
        if loaded != raw:
            raise AssertionError("real sigrok archive changed input samples")
        pcm, report = decode(loaded)
        if pcm != struct.pack("<8h", *values):
            raise AssertionError("real sigrok archive word decode mismatch")
        print(
            json.dumps(
                {
                    "real_sigrok_archive_passed": True,
                    "frames": report["frames"],
                    "metadata": metadata,
                }
            )
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["--sigrok-crosscheck"]:
        sigrok_crosscheck()
    else:
        unittest.main()
