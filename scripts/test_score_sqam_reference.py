"""Encoded-file integrity checks for private SQAM scoring inputs."""

import io
import json
from pathlib import Path
import tempfile
import unittest
import wave
import zlib

from lc3_reference import CorpusError, PROFILES, full_decode_container, sha256
from prepare_sqam_reference import ITEMS, SOX_SHA256, SQAM_ARCHIVE_SHA256
from score_sqam_reference import validate
from test_lc3_reference import container
from lc3_target_results import parse
from lc3_decode_embed import sqam_case


def wav(count):
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setparams((1, 2, 48000, count, "NONE", "not compressed"))
        writer.writeframes(b"\x01\x00" * count)
    return out.getvalue()


class PrivateReferenceIntegrity(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "material").mkdir()
        evidence = self.root / "private-evidence"
        evidence.mkdir()
        record = {
            "status": "complete",
            "sqam_archive_sha256": SQAM_ARCHIVE_SHA256,
            "sox": {"archive_sha256": SOX_SHA256},
            "sources": [],
            "cases": [],
        }
        for name, _, _, _ in ITEMS:
            identity = "sqam." + name.lower()
            count = 480000 if name == "ABBA" else 960
            source = wav(count)
            (self.root / "material" / (identity + ".wav")).write_bytes(source)
            record["sources"].append(
                {
                    "id": identity,
                    "path": identity + ".wav",
                    "samples": count,
                    "sha256": sha256(source),
                }
            )
            for profile, geometry in PROFILES.items():
                data, frames = container(count, profile)
                files = {
                    "reference.bin": data,
                    "full-decode.bin": full_decode_container(data, profile, count),
                    "pcm-wrapper.wav": source,
                    "pcm-full.wav": wav(len(frames) * geometry["samples"]),
                }
                case = f"{profile}-{identity}"
                for repeat in range(2):
                    directory = evidence / (case + f"-r{repeat}")
                    directory.mkdir()
                    for filename, value in files.items():
                        (directory / filename).write_bytes(value)
                (evidence / (case + "-r0.stdout")).write_text(
                    json.dumps(
                        {
                            "admin": False,
                            "input_sha256": sha256(source),
                            "files": [
                                {"name": filename, "sha256": sha256(value)}
                                for filename, value in files.items()
                            ],
                        }
                    )
                )
                record["cases"].append(
                    {
                        "source_id": identity,
                        "profile": profile,
                        "directory": "private-evidence/" + case + "-r0",
                        "frame_count": len(frames),
                        "frame_sha256": [sha256(frame) for frame in frames],
                    }
                )
        self.record = record
        self.save()

    def save(self):
        (self.root / "preparation.json").write_text(json.dumps(self.record))

    def test_complete_encoded_inventory_returns_exact_frames_and_pcm(self):
        prepared = validate(self.root)
        self.assertEqual(len(prepared), 18)
        for row, payload, pcm in prepared:
            geometry = PROFILES[row["profile"]]
            self.assertEqual(len(payload), row["frame_count"] * geometry["octets"])
            self.assertEqual(
                pcm, b"\x01\x00" * row["frame_count"] * geometry["samples"]
            )

    def test_duplicate_case_cannot_replace_missing_case(self):
        self.record["cases"][-1] = self.record["cases"][0]
        self.save()
        with self.assertRaisesRegex(CorpusError, "inventory"):
            validate(self.root)

    def transcript(self, profile):
        case, digest = sqam_case(self.root, "sqam.abba", profile)
        nonce = "0123456789abcdef" * 2
        lines = [
            f"LC3_START nonce={nonce} reference={digest}",
            f"LC3_CASE source=sqam.abba profile={profile} frames={case['frame_count']} samples={case['samples_per_frame']}",
        ]
        size = case["samples_per_frame"] * 2
        for index in range(case["frame_count"]):
            pcm = case["oracle"][index * size : (index + 1) * size]
            lines.append(f"LC3_PCM frame={index} crc={zlib.crc32(pcm):08x} {pcm.hex()}")
        lines.extend(
            [
                f"LC3_CASE_END total={case['frame_count']} plc=0 errors=0",
                f"LC3_END nonce={nonce} cases=1",
            ]
        )
        return ("\r\n".join(lines) + "\r\n").encode(), nonce

    def test_longest_target_transcripts_preserve_full_padding_and_extent(self):
        for profile in PROFILES:
            raw, nonce = self.transcript(profile)
            outputs = parse(
                raw, self.root, nonce, sqam=True, source="sqam.abba", profile=profile
            )
            self.assertEqual(len(outputs), 1)
            self.assertTrue(outputs[0][2]["zero_error"])
            self.assertEqual(
                len(outputs[0][1]),
                outputs[0][0]["frame_count"] * PROFILES[profile]["samples"] * 2,
            )

    def test_target_checksum_terminal_and_fresh_identity_fail_closed(self):
        raw, nonce = self.transcript("7p5ms")
        for bad in (
            raw.replace(b"cases=1", b"cases=6"),
            raw.replace(b"crc=", b"crc=0", 1),
            raw.replace(nonce.encode(), b"0" * 32),
            raw[:-80],
            raw + b"LC3_END replay\r\n",
        ):
            with self.subTest(length=len(bad)):
                with self.assertRaises(CorpusError):
                    parse(
                        bad,
                        self.root,
                        nonce,
                        sqam=True,
                        source="sqam.abba",
                        profile="7p5ms",
                    )
        with self.assertRaisesRegex(CorpusError, "unknown SQAM"):
            sqam_case(self.root, "missing", "10ms")

    def test_pcm_corruption_and_repeat_drift_rejected(self):
        path = self.root / self.record["cases"][0]["directory"] / "pcm-full.wav"
        original = path.read_bytes()
        path.write_bytes(original[:-2] + b"\x02\x00")
        with self.assertRaisesRegex(CorpusError, "artifact drift"):
            validate(self.root)
        path.write_bytes(original)
        repeat = path.parent.with_name(path.parent.name[:-1] + "1") / path.name
        repeat.write_bytes(original[:-2] + b"\x02\x00")
        with self.assertRaisesRegex(CorpusError, "repeatability"):
            validate(self.root)

    def test_source_drift_and_symlink_rejected(self):
        path = self.root / "material" / self.record["sources"][0]["path"]
        original = path.read_bytes()
        path.write_bytes(original[:-2] + b"\x02\x00")
        with self.assertRaisesRegex(CorpusError, "source drift"):
            validate(self.root)
        target = self.root / "alias.wav"
        target.write_bytes(original)
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(CorpusError):
            validate(self.root)

    def test_container_extent_remains_strict_even_with_updated_file_hash(self):
        row = self.record["cases"][0]
        path = self.root / row["directory"] / "reference.bin"
        data = path.read_bytes()[:-1]
        path.write_bytes(data)
        (path.parent.with_name(path.parent.name[:-1] + "1") / path.name).write_bytes(
            data
        )
        native_path = self.root / "private-evidence" / (path.parent.name + ".stdout")
        native = json.loads(native_path.read_text())
        next(entry for entry in native["files"] if entry["name"] == path.name)[
            "sha256"
        ] = sha256(data)
        native_path.write_text(json.dumps(native))
        with self.assertRaisesRegex(CorpusError, "truncated|extent|payload"):
            validate(self.root)


if __name__ == "__main__":
    unittest.main()
