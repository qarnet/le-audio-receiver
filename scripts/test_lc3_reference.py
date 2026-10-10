#!/usr/bin/env python3
"""Public CLI behavior for frozen sources and strict reference extraction."""

import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

REPO = Path(__file__).resolve().parents[1]
CORPUS = REPO / "tests/fixtures/lc3_reference"
CLI = REPO / "scripts/lc3_reference.py"


def container(samples=960, profile="10ms"):
    frame_samples, octets, duration = (
        (480, 120, 1000) if profile == "10ms" else (360, 90, 750)
    )
    count = (samples + frame_samples - 1) // frame_samples
    # Opaque payloads exercise framing, not codec bitstream correctness.
    header = struct.pack(
        "<9H", 0xCC1C, 18, 480, 960, 1, duration, 0, samples & 0xFFFF, samples >> 16
    )
    frames = [bytes([i % 256]) * octets for i in range(count)]
    return header + b"".join(struct.pack("<H", octets) + f for f in frames), frames


class ReferenceCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def cli(self, *arguments):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, arguments)],
            capture_output=True,
            text=True,
            timeout=40,
        )

    def extract(self, blob, profile="10ms", samples=960, digest=None, output=None):
        source = self.root / "input.bin"
        source.write_bytes(blob)
        output = output or self.root / "output"
        result = self.cli(
            "extract",
            "--container",
            source,
            "--profile",
            profile,
            "--samples",
            samples,
            "--sha256",
            digest or hashlib.sha256(blob).hexdigest(),
            "--output",
            output,
        )
        return result, output

    def test_complete_payload_excludes_all_wrapper_bytes(self):
        for profile, samples in (("10ms", 961), ("7p5ms", 721)):
            with self.subTest(profile=profile):
                blob, frames = container(samples, profile)
                output = self.root / profile
                result, _ = self.extract(blob, profile, samples, output=output)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((output / "frames.lc3").read_bytes(), b"".join(frames))
                metadata = json.loads((output / "extraction.json").read_text())
                self.assertEqual(metadata["frame_count"], 3)
                normalized = (output / "full-decode.bin").read_bytes()
                self.assertEqual(normalized[:14], blob[:14])
                self.assertEqual(normalized[18:], blob[18:])
                self.assertEqual(
                    struct.unpack_from("<I", normalized, 14)[0],
                    3 * (480 if profile == "10ms" else 360),
                )

    def test_bad_containers_never_publish_partial_results(self):
        good, _ = container()
        invalid = {
            "short_header": good[:17],
            "short_length": good[:-121],
            "short_payload": good[:-1],
            "missing_frame": good[:-122],
            "extra_frame": good + good[18:140],
        }
        for offset, value in (
            (0, 0),
            (2, 20),
            (4, 441),
            (6, 959),
            (8, 2),
            (10, 750),
            (12, 1),
            (14, 959),
        ):
            changed = bytearray(good)
            struct.pack_into("<H", changed, offset, value)
            invalid[f"header_{offset}"] = bytes(changed)
        for value in (0, 90, 119, 121, 65535):
            changed = bytearray(good)
            struct.pack_into("<H", changed, 18, value)
            invalid[f"frame_length_{value}"] = bytes(changed)
        for name, blob in invalid.items():
            with self.subTest(name=name):
                output = self.root / name
                result, _ = self.extract(blob, output=output)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("corpus rejected", result.stderr)
                self.assertFalse(output.exists())
                self.assertFalse(list(self.root.glob(".lc3-extract-*")))

    def test_hash_mismatch_rejected_and_valid_retry_succeeds(self):
        blob, _ = container()
        result, output = self.extract(blob, digest="0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())
        result, _ = self.extract(blob)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_existing_empty_and_nonempty_destinations_preserved(self):
        blob, _ = container()
        for populated in (False, True):
            output = self.root / str(populated)
            output.mkdir()
            if populated:
                (output / "owner.txt").write_text("preserve")
            result, _ = self.extract(blob, output=output)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                sorted(p.name for p in output.iterdir()),
                ["owner.txt"] if populated else [],
            )

    def test_concurrent_publish_has_one_winner(self):
        blob, frames = container()
        source = self.root / "input.bin"
        source.write_bytes(blob)
        output = self.root / "winner"
        command = [
            sys.executable,
            str(CLI),
            "extract",
            "--container",
            str(source),
            "--profile",
            "10ms",
            "--samples",
            "960",
            "--sha256",
            hashlib.sha256(blob).hexdigest(),
            "--output",
            str(output),
        ]
        children = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(3)
        ]
        for child in children:
            child.communicate(timeout=30)
        self.assertEqual(sorted(child.returncode for child in children), [0, 1, 1])
        self.assertEqual((output / "frames.lc3").read_bytes(), b"".join(frames))
        self.assertFalse(list(self.root.glob(".lc3-extract-*")))

    def test_source_corpus_is_sealed_and_indexed(self):
        verified = self.cli("verify", "--root", CORPUS, "--sources-only")
        self.assertEqual(verified.returncode, 0, verified.stderr)
        result = json.loads(verified.stdout)
        self.assertGreaterEqual(result["sources"], 40)
        listing = self.cli("index", "--root", CORPUS)
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("syn.stereo_channel_id_left_mono", listing.stdout)
        self.assertIn("real.speech_female.0", listing.stdout)

    def test_source_corruption_unlisted_files_and_path_escape_rejected(self):
        copied = self.root / "corpus"
        shutil.copytree(CORPUS / "source", copied / "source")
        shutil.copyfile(CORPUS / "source-index.json", copied / "source-index.json")
        index = json.loads((copied / "source-index.json").read_text())
        target = copied / index["resources"][0]["path"]
        original = target.read_bytes()
        target.write_bytes(original[:-1])
        self.assertNotEqual(
            self.cli("verify", "--root", copied, "--sources-only").returncode, 0
        )
        target.write_bytes(original)
        extra = copied / "source/extra.wav"
        extra.write_bytes(original)
        self.assertNotEqual(
            self.cli("verify", "--root", copied, "--sources-only").returncode, 0
        )
        extra.unlink()
        index["files"][0]["path"] = "source/../../escape.wav"
        (copied / "source-index.json").write_text(json.dumps(index))
        self.assertNotEqual(
            self.cli("verify", "--root", copied, "--sources-only").returncode, 0
        )

    def test_generator_refuses_frozen_destination_and_reproduces_fixtures(self):
        generator = CORPUS / "source/synthetic/generate_signals.py"
        output = self.root / "owner"
        output.mkdir()
        marker = output / "owner.txt"
        marker.write_text("keep")
        rejected = subprocess.run(
            [sys.executable, str(generator), "--output", str(output)],
            capture_output=True,
            timeout=30,
        )
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(marker.read_text(), "keep")
        self.assertEqual(list(output.iterdir()), [marker])
        generated = self.root / "generated"
        accepted = subprocess.run(
            [sys.executable, str(generator), "--output", str(generated)],
            capture_output=True,
            timeout=40,
        )
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        for path in (CORPUS / "source/synthetic/wav").glob("*.wav"):
            self.assertEqual(
                (generated / "wav" / path.name).read_bytes(), path.read_bytes()
            )
        self.assertEqual(
            (generated / "manifest.json").read_bytes(),
            (CORPUS / "source/synthetic/manifest.json").read_bytes(),
        )

    def test_metadata_types_rights_and_intents_rejected(self):
        copied = self.root / "metadata"
        shutil.copytree(CORPUS / "source", copied / "source")
        original = json.loads((CORPUS / "source-index.json").read_text())
        mutations = [
            ("schema_version", True),
            ("resources", ["not-a-record"]),
            ("test_intents", {}),
            ("test_intents", {"broken": None}),
            ("routing", None),
            ("routing", [None]),
            ("routing", original["routing"] + [original["routing"][0]]),
        ]
        for field, value in mutations:
            changed = json.loads(json.dumps(original))
            changed[field] = value
            (copied / "source-index.json").write_text(json.dumps(changed))
            rejected = self.cli("verify", "--root", copied, "--sources-only")
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("corpus rejected", rejected.stderr)
        for field, value in (
            ("samples", True),
            ("license_spdx", "unknown"),
            ("license_notice", "missing.txt"),
            ("intended_uses", ["imaginary-proof"]),
        ):
            changed = json.loads(json.dumps(original))
            changed["resources"][0][field] = value
            (copied / "source-index.json").write_text(json.dumps(changed))
            rejected = self.cli("verify", "--root", copied, "--sources-only")
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("corpus rejected", rejected.stderr)

    def test_windows_generation_rejects_unsafe_setup_before_any_output(self):
        generator = REPO / "scripts/generate_lc3_reference.py"
        key = self.root / "placeholder-key"
        key.write_text("not a credential; setup must fail before SSH")
        output = self.root / "never-published"
        base = [
            sys.executable,
            str(generator),
            "--root",
            str(CORPUS),
            "--output",
            str(output),
            "--user",
            "standard-user",
            "--identity",
            str(key),
        ]
        for extra in (
            ["--host=-unexpected-option", "--remote-exe", r"C:\private\LC3.exe"],
            ["--host", "invalid.test", "--remote-exe", "not-an-absolute-executable"],
        ):
            rejected = subprocess.run(
                base + extra, capture_output=True, text=True, timeout=20
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(output.exists())
            self.assertIn("generation failed", rejected.stderr)

    def test_complete_frozen_reference_matrix_available_without_windows(self):
        result = self.cli("verify", "--root", CORPUS)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["reference_cases"], 72)
        listing = self.cli("index", "--root", CORPUS, "--references", "--markdown")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("Frozen reference data index", listing.stdout)
        self.assertIn("syn.impulse_480samples_at", listing.stdout)
        self.assertIn("pcm-full.wav", listing.stdout)

    def test_reference_mutations_rejected_even_after_artifact_hash_update(self):
        copied = self.root / "reference-corruption"
        shutil.copytree(CORPUS, copied)
        original_index = json.loads((copied / "reference-index.json").read_text())
        for kind in ("container", "frames", "pcm_wrapper"):
            changed = json.loads(json.dumps(original_index))
            entry = changed["cases"][0][kind]
            path = copied / entry["path"]
            original = path.read_bytes()
            blob = bytearray(original)
            if kind == "container":
                struct.pack_into("<H", blob, 4, 441)
            elif kind == "frames":
                blob[0] ^= 1
            else:
                # Native WAVs may carry ancillary chunks. Change actual PCM,
                # not a guessed byte offset into their header/metadata.
                with wave.open(io.BytesIO(original), "rb") as reader:
                    parameters = reader.getparams()
                    pcm = bytearray(reader.readframes(reader.getnframes()))
                pcm[0] ^= 1
                encoded = io.BytesIO()
                with wave.open(encoded, "wb") as writer:
                    writer.setparams(parameters)
                    writer.writeframes(pcm)
                blob = bytearray(encoded.getvalue())
            path.write_bytes(blob)
            entry["sha256"] = hashlib.sha256(blob).hexdigest()
            (copied / "reference-index.json").write_text(json.dumps(changed))
            rejected = self.cli("verify", "--root", copied)
            self.assertNotEqual(rejected.returncode, 0, kind)
            self.assertIn("corpus rejected", rejected.stderr)
            path.write_bytes(original)
        for field, value in (
            ("repeatability", "unverified"),
            ("state", "reset_each_frame"),
            ("license_spdx", "unknown"),
        ):
            changed = json.loads(json.dumps(original_index))
            changed["cases"][0][field] = value
            (copied / "reference-index.json").write_text(json.dumps(changed))
            self.assertNotEqual(self.cli("verify", "--root", copied).returncode, 0)
        changed = json.loads(json.dumps(original_index))
        changed["cases"].pop()
        (copied / "reference-index.json").write_text(json.dumps(changed))
        self.assertNotEqual(self.cli("verify", "--root", copied).returncode, 0)
        for field, value in (("tool", None), ("cases", [None])):
            changed = json.loads(json.dumps(original_index))
            changed[field] = value
            (copied / "reference-index.json").write_text(json.dumps(changed))
            rejected = self.cli("verify", "--root", copied)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("corpus rejected", rejected.stderr)
            self.assertNotIn("Traceback", rejected.stderr)
        for field, value in (
            ("padding_samples", False),
            ("frame_count", float(original_index["cases"][0]["frame_count"])),
        ):
            changed = json.loads(json.dumps(original_index))
            changed["cases"][0][field] = value
            (copied / "reference-index.json").write_text(json.dumps(changed))
            self.assertNotEqual(self.cli("verify", "--root", copied).returncode, 0)

    def test_actual_reference_layouts_preserve_channel_and_frame_order(self):
        source_index = json.loads((CORPUS / "source-index.json").read_text())
        reference = json.loads((CORPUS / "reference-index.json").read_text())
        cases = {
            (case["source_id"], case["profile"]): case for case in reference["cases"]
        }

        for profile, octets in (("10ms", 120), ("7p5ms", 90)):
            for route in source_index["routing"]:
                with self.subTest(profile=profile, route=route["id"]):
                    output = self.root / (profile + "-" + route["id"])
                    result = self.cli(
                        "layout",
                        "--root",
                        CORPUS,
                        "--profile",
                        profile,
                        "--route",
                        route["id"],
                        "--output",
                        output,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    left, right = (
                        cases[(route["left"], profile)],
                        cases[(route["right"], profile)],
                    )
                    lraw = (CORPUS / left["frames"]["path"]).read_bytes()
                    rraw = (CORPUS / right["frames"]["path"]).read_bytes()
                    self.assertEqual((output / "modea-left.lc3").read_bytes(), lraw)
                    self.assertEqual((output / "modea-right.lc3").read_bytes(), rraw)
                    modeb = (output / "modeb.lr.lc3").read_bytes()
                    for i in range(left["frame_count"]):
                        self.assertEqual(
                            modeb[i * 2 * octets : (i + 1) * 2 * octets],
                            lraw[i * octets : (i + 1) * octets]
                            + rraw[i * octets : (i + 1) * octets],
                        )
                    with wave.open(
                        str(CORPUS / left["pcm_full"]["path"]), "rb"
                    ) as reader:
                        lpcm = reader.readframes(reader.getnframes())
                    with wave.open(
                        str(CORPUS / right["pcm_full"]["path"]), "rb"
                    ) as reader:
                        rpcm = reader.readframes(reader.getnframes())
                    with wave.open(str(output / "pcm-full-stereo.wav"), "rb") as reader:
                        self.assertEqual(
                            (
                                reader.getnchannels(),
                                reader.getsampwidth(),
                                reader.getframerate(),
                            ),
                            (2, 2, 48000),
                        )
                        stereo = reader.readframes(reader.getnframes())
                    self.assertEqual(
                        stereo,
                        b"".join(
                            lpcm[i : i + 2] + rpcm[i : i + 2]
                            for i in range(0, len(lpcm), 2)
                        ),
                    )

    def test_vendor_binary_and_incomplete_matrix_never_accepted(self):
        copied = self.root / "vendor-injection"
        shutil.copytree(CORPUS, copied)
        (copied / "LC3.exe").write_bytes(b"not executable; forbidden corpus material")
        rejected = self.cli("verify", "--root", copied)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("vendor binary", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
