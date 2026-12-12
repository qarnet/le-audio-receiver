"""Encoded real-corpus receiver/intent accounting and negative controls."""

import copy
import json
from pathlib import Path
import struct
import unittest
import zlib

from bap_central_corpus import FrozenSource
from lc3_delivery import account, parse_receiver
from lc3_radio_run import evaluate_receiver
from lc3_reference import CorpusError, sha256

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures/lc3_reference"
NONCE = "1234567890abcdef1234567890abcdef"


class DeliveryAccounting(unittest.TestCase):
    def fixture(self, mode="mono"):
        source = FrozenSource.load(
            ROOT,
            "10ms",
            mode,
            source="syn.noise_fir" if mode == "mono" else None,
            route=None if mode == "mono" else "noise_vs_envelope",
        )
        streams = 2 if mode == "stereo_a" else 1
        intent = {
            "schema_version": 1,
            "nonce": NONCE,
            "source_ids": list(source.source_ids),
            "payload_sha256": [sha256(p) for p in source.payloads],
            "frame_us": source.frame_us,
            "profile": source.profile,
            "mode": mode,
            "reference_index_sha256": source.reference_index_sha256,
            "intended_events": source.count,
            "event_payload_sha256": [
                [sha256(p) for p in source.frame(i)] for i in range(source.count)
            ],
        }
        terminal = {
            "schema_version": 1,
            "nonce": NONCE,
            "intended_events": source.count,
            "error": None,
            "submission_complete": True,
            "complete_events": source.count,
            "submitted_per_stream": [source.count] * streams,
        }
        rows, received = [], []
        for i in range(source.count):
            for stream, payload in enumerate(source.frame(i)):
                rows.append(
                    {
                        "nonce": NONCE,
                        "event": i,
                        "stream": stream,
                        "submitted": True,
                        "payload_sha256": sha256(payload),
                        "bytes": len(payload),
                    }
                )
                received.append(
                    {
                        "slot": stream,
                        "sequence": (65530 + i) & 65535,
                        "flags": 3,
                        "timestamp": i * 10000,
                        "payload": payload,
                    }
                )
        return (
            source,
            intent,
            "\n".join(json.dumps(r) for r in rows),
            terminal,
            received,
        )

    def test_all_modes_exact_content_and_sequence_wrap(self):
        for mode in ("mono", "stereo_a", "stereo_b"):
            with self.subTest(mode=mode):
                source, intent, rows, terminal, received = self.fixture(mode)
                result = account(source, intent, rows, terminal, received, NONCE)
                self.assertTrue(result["complete_delivery"])

    def test_first_last_and_interior_erasure_never_redefine_extent(self):
        source, intent, rows, terminal, received = self.fixture()
        received = [
            r for i, r in enumerate(received) if i not in (0, 17, source.count - 1)
        ]
        result = account(source, intent, rows, terminal, received, NONCE)
        self.assertFalse(result["complete_delivery"])
        self.assertEqual(
            result["streams"][0]["missing_indices"], [0, 17, source.count - 1]
        )
        valid = source.count - 3
        uart = (
            f"LC3_RX_ARM nonce={NONCE} records=512 bytes=32768\r\n"
            f"Stream[0] summary: SDUs={valid} decoded={source.count} plc=3 "
            f"decode_err=0 i2s_underrun=0 stream_reset=0 empty_sdu=0 rx_valid={valid} "
            "rx_error=0 rx_lost=3 rx_unknown=0 rx_no_ts=0\r\n"
        ).encode()
        self.assertTrue(evaluate_receiver(uart, result)["passed"])
        extra = uart.replace(f"={valid} ".encode(), f"={valid + 1} ".encode())
        self.assertFalse(evaluate_receiver(extra, result)["passed"])

    def test_receiver_transport_checks_are_separate_from_content_mapping(self):
        source, intent, rows, terminal, received = self.fixture("stereo_a")
        delivery = account(source, intent, rows, terminal, received, NONCE)
        arm = f"LC3_RX_ARM nonce={NONCE} records=512 bytes=32768\r\n".encode()

        def summary(slot, decoded, plc):
            return (
                f"<inf> bt_bap: Stream[{slot}] summary: SDUs={source.count} "
                f"decoded={decoded} plc={plc} decode_err=0 i2s_underrun=0 "
                f"stream_reset=0 empty_sdu=0 rx_valid={source.count} rx_error=0 "
                "rx_lost=0 rx_unknown=0 rx_no_ts=0\r\n"
            ).encode()

        # Audio stats reset on the first disable, while RX counters are per slot.
        first, second = summary(1, 180, 9), summary(0, 0, 0)
        clean = arm + first + second
        self.assertTrue(evaluate_receiver(clean, delivery)["passed"])
        for raw in (
            arm + first,
            clean + second,
            clean + b"Stream[0] summary: SDUs=broken\r\n",
            first + arm + second,
            clean.replace(NONCE.encode(), b"0" * 32),
            clean.replace(b"plc=9", b"plc=10"),
            clean.replace(b"decoded=0 plc=0", b"decoded=0 plc=1"),
            clean.replace(b"decoded=180 plc=9", b"decoded=0 plc=0"),
            clean.replace(b"rx_valid=90", b"rx_valid=89"),
            clean.replace(b"rx_error=0", b"rx_error=1"),
            clean.replace(b"i2s_underrun=0", b"i2s_underrun=1"),
            clean + b"<wrn> bt_bap: unexpected warning\r\n",
        ):
            with self.subTest(raw=raw):
                result = evaluate_receiver(raw, delivery)
                self.assertFalse(result["passed"])
                self.assertTrue(result["violations"])
        self.assertTrue(delivery["complete_delivery"])

    def test_inconsistent_intent_or_contradictory_submission_is_rejected(self):
        source, intent, rows, terminal, received = self.fixture("stereo_a")
        for key, value in (
            ("source_ids", intent["source_ids"][::-1]),
            ("payload_sha256", intent["payload_sha256"][::-1]),
            ("frame_us", 7500),
            ("schema_version", 2),
        ):
            with self.subTest(key=key), self.assertRaises(CorpusError):
                account(source, {**intent, key: value}, rows, terminal, received, NONCE)
        for key, value in (
            ("error", "cancelled"),
            ("intended_events", source.count + 1),
            ("submission_complete", "false"),
        ):
            with self.subTest(key=key), self.assertRaises(CorpusError):
                account(source, intent, rows, {**terminal, key: value}, received, NONCE)
        first, rest = rows.split("\n", 1)
        for key, value in (
            ("submitted", "false"),
            ("error", "short write"),
            ("stream", False),
        ):
            bad = json.dumps({**json.loads(first), key: value}) + "\n" + rest
            with self.subTest(key=key), self.assertRaises(CorpusError):
                account(source, intent, bad, terminal, received, NONCE)
        with self.assertRaisesRegex(CorpusError, "malformed submission"):
            account(source, intent, rows[:-1], terminal, received, NONCE)

    def test_corruption_duplicate_reorder_wrong_stream_and_stale_fail(self):
        source, intent, rows, terminal, received = self.fixture("stereo_a")
        variants = []
        bad = copy.deepcopy(received)
        bad[0]["payload"] = b"\xff" * len(bad[0]["payload"])
        variants.append(bad)
        variants.append(received[:3] + [received[0]] + received[3:])
        variants.append([received[2], received[1], received[0]] + received[3:])
        bad = copy.deepcopy(received)
        bad[0]["slot"] = 1
        variants.append(bad)
        for i, data in enumerate(variants):
            with self.subTest(i=i), self.assertRaises(CorpusError):
                account(source, intent, rows, terminal, data, NONCE)
        with self.assertRaises(CorpusError):
            account(source, intent, rows, terminal, received, "0" * 32)
        with self.assertRaises(CorpusError):
            account(
                source,
                intent,
                "\n".join(rows.splitlines()[1:]),
                terminal,
                received,
                NONCE,
            )

    def test_repeated_silence_is_explicitly_ambiguous(self):
        source = FrozenSource.load(ROOT, "10ms", "mono", source="syn.silence_aligned")
        _, intent, _, terminal, _ = self.fixture()
        intent["source_ids"] = list(source.source_ids)
        intent["payload_sha256"] = [sha256(p) for p in source.payloads]
        intent["event_payload_sha256"] = [
            [sha256(source.frame(i)[0])] for i in range(source.count)
        ]
        rows = "\n".join(
            json.dumps(
                {
                    "nonce": NONCE,
                    "event": i,
                    "stream": 0,
                    "submitted": True,
                    "payload_sha256": intent["event_payload_sha256"][i][0],
                    "bytes": 120,
                }
            )
            for i in range(source.count)
        )
        received = [
            {
                "slot": 0,
                "sequence": i,
                "flags": 3,
                "timestamp": i * 10000,
                "payload": source.frame(i)[0],
            }
            for i in range(source.count)
        ]
        with self.assertRaisesRegex(CorpusError, "ambiguous"):
            account(source, intent, rows, terminal, received, NONCE)

    def test_encoded_export_checks_metadata_crc_completeness_and_nonce(self):
        _, _, _, _, records = self.fixture()
        lines = [
            f"LC3_RX_BEGIN version=1 nonce={NONCE} count={len(records)} bytes={sum(len(r['payload']) for r in records)} dropped=0 oversize=0 expired=0"
        ]
        for i, r in enumerate(records):
            data = r["payload"]
            header = struct.pack(
                "<IIHHHH",
                i,
                r["timestamp"],
                r["sequence"],
                len(data),
                r["slot"],
                r["flags"],
            )
            crc = zlib.crc32(data, zlib.crc32(header))
            lines.append(
                f"LC3_RX i={i} slot={r['slot']} seq={r['sequence']} flags=3 ts={r['timestamp']} length={len(data)} crc={crc:08x} data={data.hex()}"
            )
        lines.append(f"LC3_RX_END nonce={NONCE} count={len(records)}")
        raw = ("\n".join(lines) + "\n").encode()
        self.assertEqual(parse_receiver(raw, NONCE), records)
        self.assertEqual(parse_receiver(b"uart:~$ " + raw, NONCE), records)
        for corrupt in (
            raw[:-20],
            raw.replace(b"dropped=0", b"dropped=1", 1),
            raw.replace(b"slot=0", b"slot=1", 1),
            raw + raw,
            raw.replace(b"expired=0", b"expired=01", 1),
            lines[1].encode() + b"\n" + raw,
            raw + lines[-1].encode() + b"\n",
        ):
            with self.subTest(size=len(corrupt)), self.assertRaises(CorpusError):
                parse_receiver(corrupt, NONCE)


if __name__ == "__main__":
    unittest.main()
