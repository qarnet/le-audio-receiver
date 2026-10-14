"""Encoded target transcript checks, not substitute physical execution."""

import json
from pathlib import Path
import unittest
import zlib

from lc3_decode_embed import SOURCES
from lc3_reference import CorpusError, pcm_wav, sha256
from lc3_target_results import parse

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures/lc3_reference"
NONCE = "0123456789abcdef0123456789abcdef"


class TargetTranscript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((ROOT / "reference-index.json").read_text())
        lines = [
            f"LC3_START nonce={NONCE} reference={sha256((ROOT / 'reference-index.json').read_bytes())}"
        ]
        for c in manifest["cases"]:
            if c["source_id"] not in SOURCES:
                continue
            lines.append(
                f"LC3_CASE source={c['source_id']} profile={c['profile']} frames={c['frame_count']} samples={c['samples_per_frame']}"
            )
            pcm = pcm_wav((ROOT / c["pcm_full"]["path"]).read_bytes())["pcm"]
            n = c["samples_per_frame"] * 2
            for i in range(c["frame_count"]):
                block = pcm[i * n : (i + 1) * n]
                lines.append(
                    f"LC3_PCM frame={i} crc={zlib.crc32(block):08x} {block.hex()}"
                )
            lines.append(f"LC3_CASE_END total={c['frame_count']} plc=0 errors=0")
        lines.append(f"LC3_END nonce={NONCE} cases=6")
        cls.raw = ("\n".join(lines) + "\n").encode()

    def test_complete_encoded_transcript_preserves_all_samples(self):
        results = parse(b"prior boot tail\n" + self.raw, ROOT, NONCE)
        self.assertEqual(len(results), 6)
        self.assertTrue(all(m["zero_error"] for _, _, m in results))

    def test_stale_nonce_truncation_replay_event_order_and_fault_counts(self):
        variants = [
            self.raw.replace(NONCE.encode(), b"0" * 32),
            self.raw[:-100],
            self.raw + self.raw,
            self.raw.replace(b"LC3_PCM frame=1 ", b"LC3_PCM frame=0 ", 1),
            self.raw.replace(b"plc=0 errors=0", b"plc=1 errors=0", 1),
            self.raw.replace(b"LC3_PCM frame=0 ", b"LC3_PCM frame=0 f", 1),
            self.raw.replace(b"LC3_END", b"WARNING: unexpected\nLC3_END"),
        ]
        for i, raw in enumerate(variants):
            with self.subTest(i=i), self.assertRaises(CorpusError):
                parse(raw, ROOT, NONCE)


if __name__ == "__main__":
    unittest.main()
