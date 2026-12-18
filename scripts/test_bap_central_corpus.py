"""Actual encoded datagram traffic, finite EOF and per-stream failure tests."""

import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest import mock
import subprocess
import sys

from bap_central_corpus import CorpusStreamError, FiniteWriter, FrozenSource
from bap_central import CentralCleanup
from bap_central_endpoint import frozen_transport_properties, selected_config
from lc3_delivery import account_files
from lc3_reference import CorpusError

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures/lc3_reference"
NONCE = "0123456789abcdef0123456789abcdef"


class FrozenDatagrams(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "run"

    def endpoints(self, mode, profile="10ms"):
        allocations = (
            (1, 2) if mode == "stereo_a" else (3,) if mode == "stereo_b" else (1,)
        )
        records, peers, owners = [], [], []
        for channel in allocations:
            owned, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            self.addCleanup(owned.close)
            self.addCleanup(peer.close)
            peer.settimeout(2)
            size = 120 if profile == "10ms" else 90
            properties = frozen_transport_properties(
                {
                    "Codec": 6,
                    "Configuration": selected_config(channel, profile),
                    "QoS": {
                        "Interval": 10000 if profile == "10ms" else 7500,
                        "SDU": size * (2 if channel == 3 else 1),
                    },
                },
                profile,
            )
            records.append(
                dict(properties, fd=owned.fileno(), channel_alloc=channel, write_mtu=240)
            )
            peers.append(peer)
            owners.append(owned)
        return records, peers, owners

    def source(self, mode="mono", profile="10ms"):
        return FrozenSource.load(
            ROOT,
            profile,
            mode,
            source="syn.impulse_480samples_at" if mode == "mono" else None,
            route=None if mode == "mono" else "distinct_lr",
        )

    def test_all_profiles_modes_exact_packet_order_and_no_tail(self):
        manifest = json.loads((ROOT / "reference-index.json").read_text())
        inventory = {(c["source_id"], c["profile"]): c for c in manifest["cases"]}
        for profile in ("10ms", "7p5ms"):
            for mode in ("mono", "stereo_a", "stereo_b"):
                with self.subTest(profile=profile, mode=mode):
                    source = self.source(mode, profile)
                    records, peers, owners = self.endpoints(mode, profile)
                    writer = FiniteWriter(
                        source,
                        records,
                        nonce=NONCE,
                        evidence=self.output / (profile + mode),
                    )
                    self.output.mkdir(exist_ok=True)
                    raw = [
                        (
                            ROOT / inventory[(sid, profile)]["frames"]["path"]
                        ).read_bytes()
                        for sid in source.source_ids
                    ]
                    writer.start()
                    try:
                        for i in range(source.count):
                            expected = [
                                p[i * source.octets : (i + 1) * source.octets]
                                for p in raw
                            ]
                            if mode == "stereo_b":
                                expected = [b"".join(expected)]
                            for peer, payload in zip(peers, expected):
                                self.assertEqual(peer.recv(1024), payload)
                        self.assertTrue(writer.join())
                        self.assertTrue(writer.complete, str(writer.error))
                        for peer, owner in zip(peers, owners):
                            peer.settimeout(0.03)
                            with self.assertRaises(TimeoutError):
                                peer.recv(1024)
                            # Writer closes only duplicate descriptors, not caller's.
                            owner.send(b"caller still owns socket")
                            self.assertEqual(
                                peer.recv(1024), b"caller still owns socket"
                            )
                    finally:
                        writer.stop()
                        self.assertTrue(writer.join())

    def test_delivery_uses_writer_journal_and_independent_peer_bytes(self):
        source = FrozenSource.load(ROOT, "7p5ms", "stereo_a", route="noise_vs_envelope")
        records, peers, _ = self.endpoints("stereo_a", "7p5ms")
        writer = FiniteWriter(source, records[::-1], nonce=NONCE, evidence=self.output)
        received = []
        writer.start()
        try:
            for i in range(source.count):
                for slot, peer in enumerate(peers):
                    received.append(
                        {
                            "slot": slot,
                            "sequence": (65530 + i) & 65535,
                            "flags": 3,
                            "timestamp": i * source.frame_us,
                            "payload": peer.recv(1024),
                        }
                    )
            self.assertTrue(writer.join())
        finally:
            writer.stop()
            self.assertTrue(writer.join())
        result = account_files(source, self.output, received, NONCE)
        self.assertTrue(result["complete_delivery"])
        intent_path = self.output / "intent.json"
        original = intent_path.read_text()
        for key, value in (
            ("configuration_hex", selected_config(2, "7p5ms").hex()),
            ("qos", {"Interval": 10000, "SDU": 90}),
            ("write_mtu", 89),
        ):
            intent = json.loads(original)
            intent["transports"][0][key] = value
            intent_path.write_text(json.dumps(intent))
            with self.subTest(key=key), self.assertRaises(CorpusError):
                account_files(source, self.output, received, NONCE)
        intent_path.write_text(original)
        # A later valid field must not mask stale identity or a failed write.
        for name, field in (
            ("intent.json", '"nonce":"' + "0" * 32 + '"'),
            ("submission.jsonl", '"submitted":false'),
            ("result.json", '"submission_complete":false'),
        ):
            path = self.output / name
            original = path.read_text()
            path.write_text(original.replace("{", "{" + field + ",", 1))
            with self.subTest(name=name), self.assertRaisesRegex(
                CorpusError, "duplicate JSON key"
            ):
                account_files(source, self.output, received, NONCE)
            path.write_text(original)
        # A successful writer cannot hide a missing packet on the right stream.
        del received[13]
        result = account_files(source, self.output, received, NONCE)
        self.assertFalse(result["complete_delivery"])
        self.assertEqual([s["missing_indices"] for s in result["streams"]], [[], [6]])
        received[1]["payload"] = received[0]["payload"]
        with self.assertRaisesRegex(CorpusError, "wrong payload"):
            account_files(source, self.output, received, NONCE)

    def test_mode_a_rejects_aliased_socket_or_changed_channel_then_retries(self):
        source = FrozenSource.load(ROOT, "10ms", "stereo_a", route="noise_vs_envelope")
        records, peers, owners = self.endpoints("stereo_a")
        alias = owners[0].dup()
        self.addCleanup(alias.close)
        for reason, changed in (
            ("socket", dict(records[1], fd=alias.fileno())),
            (
                "channel",
                dict(records[1], configuration_hex=selected_config(1, "10ms").hex()),
            ),
        ):
            writer = FiniteWriter(
                source,
                [records[0], changed],
                nonce=NONCE,
                evidence=self.output.with_name(reason),
            )
            try:
                with self.subTest(reason=reason), self.assertRaisesRegex(
                    CorpusStreamError, reason
                ):
                    writer.start()
            finally:
                writer.stop()
                self.assertTrue(writer.join())
            for peer in peers:
                peer.setblocking(False)
                with self.assertRaises(BlockingIOError):
                    peer.recv(1024)
                peer.settimeout(2)
        writer = FiniteWriter(source, records, nonce="f" * 32, evidence=self.output)
        writer.start()
        try:
            for i in range(source.count):
                self.assertEqual(tuple(p.recv(1024) for p in peers), source.frame(i))
            self.assertTrue(writer.join())
            self.assertTrue(writer.complete)
        finally:
            writer.stop()
            self.assertTrue(writer.join())

    def test_one_mode_a_fd_failure_accounts_partial_event_and_stops_both(self):
        source = self.source("stereo_a")
        records, peers, _ = self.endpoints("stereo_a")
        peers[1].close()
        writer = FiniteWriter(source, records, nonce=NONCE, evidence=self.output)
        writer.start()
        self.assertTrue(writer.join())
        self.assertFalse(writer.complete)
        report = json.loads((self.output / "result.json").read_text())
        self.assertEqual(report["submitted_per_stream"], [1, 0])
        self.assertEqual(report["complete_events"], 0)
        self.assertGreater(report["intended_events"], 1)
        events = [
            json.loads(line)
            for line in (self.output / "submission.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(e["event"], e["stream"], e["submitted"]) for e in events],
            [(0, 0, True), (0, 1, False)],
        )
        self.assertEqual(len(peers[0].recv(1024)), 120)
        peers[0].settimeout(0.03)
        with self.assertRaises(TimeoutError):
            peers[0].recv(1024)

    def test_cancellation_is_not_finite_completion(self):
        source = self.source("stereo_b")
        records, peers, _ = self.endpoints("stereo_b")
        writer = FiniteWriter(source, records, nonce=NONCE, evidence=self.output)
        writer.start()
        peers[0].recv(1024)
        writer.stop()
        self.assertTrue(writer.join())
        self.assertFalse(writer.complete)
        report = json.loads((self.output / "result.json").read_text())
        self.assertLess(report["complete_events"], report["intended_events"])
        self.assertIn("cancelled", report["error"])

    def test_failed_thread_start_is_join_safe_and_keeps_caller_socket_usable(self):
        records, peers, owners = self.endpoints("mono")
        writer = FiniteWriter(self.source(), records, nonce=NONCE, evidence=self.output)
        with mock.patch(
            "threading.Thread.start", side_effect=RuntimeError("thread unavailable")
        ):
            with self.assertRaisesRegex(RuntimeError, "thread unavailable"):
                writer.start()
        self.assertTrue(writer.join())
        owners[0].send(b"caller socket survives setup failure")
        self.assertEqual(peers[0].recv(1024), b"caller socket survives setup failure")
        self.assertFalse(
            json.loads((self.output / "result.json").read_text())["submission_complete"]
        )

    def test_cleanup_failure_does_not_leave_later_owned_resources_open(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        cleanup = CentralCleanup()

        def failed_stop():
            raise RuntimeError("writer cleanup failure")

        cleanup.register("writer", failed_stop)
        cleanup.register("endpoint", a.close)
        cleanup.register("helper", b.close)
        with self.assertRaisesRegex(RuntimeError, "writer cleanup failure"):
            cleanup.run()
        self.assertEqual(a.fileno(), -1)
        self.assertEqual(b.fileno(), -1)
        cleanup.run()  # Idempotent after all callbacks, including failed one.

    def test_backpressure_has_bounded_failure_and_retained_partial_accounting(self):
        source = self.source("stereo_b")
        records, peers, owners = self.endpoints("stereo_b")
        owners[0].setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024)
        writer = FiniteWriter(
            source, records, nonce=NONCE, evidence=self.output, write_timeout=0.1
        )
        writer.start()
        self.assertTrue(writer.join(timeout_s=1))
        self.assertFalse(writer.complete)
        report = json.loads((self.output / "result.json").read_text())
        self.assertIn("budget exhausted", report["error"])
        self.assertLess(report["complete_events"], report["intended_events"])
        self.assertGreater(report["submitted_per_stream"][0], 0)

    def test_public_cli_verifies_selection_before_any_dbus_action(self):
        script = ROOT.parents[2] / "scripts/bap_central.py"
        for profile, octets in (("10ms", 120), ("7p5ms", 90)):
            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--mono",
                    "--corpus-source",
                    "syn.impulse_480samples_at",
                    "--corpus-profile",
                    profile,
                    "--corpus-verify-only",
                ],
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"octets/channel={octets}".encode(), result.stdout)
            self.assertNotIn(b"Connected to D-Bus", result.stdout)
        failed = subprocess.run(
            [
                sys.executable,
                str(script),
                "--mono",
                "--corpus-source",
                "not-an-indexed-source",
                "--corpus-verify-only",
            ],
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(failed.returncode, 2)
        self.assertIn(b"unknown frozen source", failed.stderr)
        self.assertNotIn(b"Connected to D-Bus", failed.stdout)

    def test_wrong_mtu_channel_count_and_existing_evidence_fail_before_writes(self):
        source = self.source("stereo_a")
        records, peers, _ = self.endpoints("stereo_a")
        for changed in (
            [records[0]],
            [dict(records[0], channel_alloc=2), records[1]],
            [dict(records[0], write_mtu=89), records[1]],
        ):
            with self.assertRaises(CorpusStreamError):
                FiniteWriter(source, changed, nonce=NONCE, evidence=self.output)
        self.output.mkdir()
        sentinel = self.output / "sentinel"
        sentinel.write_bytes(b"existing evidence")
        writer = FiniteWriter(source, records, nonce=NONCE, evidence=self.output)
        with self.assertRaises(FileExistsError):
            writer.start()
        self.assertEqual(sentinel.read_bytes(), b"existing evidence")
        for peer in peers:
            peer.settimeout(0.03)
            with self.assertRaises(TimeoutError):
                peer.recv(1024)


if __name__ == "__main__":
    unittest.main()
