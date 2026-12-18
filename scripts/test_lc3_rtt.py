"""RTT capture ownership through real loopback traffic and child processes."""

from pathlib import Path
import sys
import struct
import tempfile
import time
import unittest
import zlib

from lc3_delivery import parse_receiver
from lc3_reference import CorpusError
from lc3_rtt import RTTReader, receiver_export, rtt_rows


SERVER = """
import socket, sys, time
s = socket.socket()
s.bind(('127.0.0.1', int(sys.argv[1])))
s.listen(1)
print('Listening on port ' + sys.argv[1] + ' for rtt connections', flush=True)
c, _ = s.accept()
c.sendall(bytes.fromhex(sys.argv[2]))
if sys.argv[3] == 'warn':
    print('Warn : unexpected RTT failure', file=sys.stderr, flush=True)
if sys.argv[3] == 'eof':
    c.close()
else:
    assert sys.stdin.buffer.read(9) == b'shutdown\x1a'
"""


class RTTLifecycle(unittest.TestCase):
    def reader(self, root, payload=b"LCARwitness", behavior="hold", **kwargs):
        reader = RTTReader("123ABC", 0x20000470, root / "capture.rtt", **kwargs)
        # Substitute only the unavailable hardware server. Capture still crosses
        # the actual subprocess, TCP, file, deadline, and shutdown boundaries.
        reader.argv = [
            sys.executable,
            "-c",
            SERVER,
            str(reader.port),
            payload.hex(),
            behavior,
        ]
        return reader

    def await_result(self, reader, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.01)
        self.fail("capture did not reach expected observable state")

    def test_capture_close_and_single_use(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reader = self.reader(root)
            try:
                reader.start()
                self.await_result(
                    reader, lambda: reader.output.read_bytes() == b"LCARwitness"
                )
            finally:
                reader.close()
            reader.close()
            with self.assertRaises(CorpusError):
                reader.start()
            self.assertEqual(reader.output.read_bytes(), b"LCARwitness")

    def test_existing_evidence_not_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "capture.rtt").write_bytes(b"original")
            reader = self.reader(root)
            with self.assertRaises(FileExistsError):
                reader.start()
            self.assertEqual(reader.output.read_bytes(), b"original")
            self.assertFalse((root / "capture.stdout").exists())

    def test_budget_retains_bounded_prefix_and_reports_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            reader = self.reader(Path(directory), b"0123456789", budget=4)
            reader.start()
            self.await_result(reader, lambda: reader.error is not None)
            with self.assertRaisesRegex(RuntimeError, "byte budget exhausted"):
                reader.close()
            self.assertEqual(reader.output.read_bytes(), b"0123")

    def test_deadline_and_unexpected_eof_report_failure(self):
        for behavior, deadline, message in (
            ("hold", 0.15, "deadline exhausted"),
            ("eof", 2, "stream ended"),
            ("warn", 2, "warned or reported error"),
        ):
            with (
                self.subTest(behavior=behavior),
                tempfile.TemporaryDirectory() as directory,
            ):
                reader = self.reader(
                    Path(directory), behavior=behavior, deadline=deadline
                )
                reader.start()
                self.await_result(reader, lambda: reader.error is not None)
                with self.assertRaisesRegex(RuntimeError, message):
                    reader.close()
                if behavior == "warn":
                    # A warning may arrive before the first socket read. Retain
                    # only bytes actually consumed, never synthesize sent bytes.
                    self.assertTrue(
                        b"LCARwitness".startswith(reader.output.read_bytes())
                    )
                else:
                    self.assertEqual(reader.output.read_bytes(), b"LCARwitness")

    def test_startup_exit_and_partial_file_collision_clean_up(self):
        for collision in (False, True):
            with (
                self.subTest(collision=collision),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                reader = self.reader(root)
                if collision:
                    (root / "capture.stderr").write_bytes(b"prior log")
                else:
                    reader.argv = [sys.executable, "-c", "raise SystemExit(7)"]
                with self.assertRaises((RuntimeError, FileExistsError)):
                    reader.start()
                reader.close()
                self.assertEqual(reader.output.read_bytes(), b"")
                if collision:
                    self.assertEqual(
                        (root / "capture.stderr").read_bytes(), b"prior log"
                    )


class RTTEncodedTraffic(unittest.TestCase):
    nonce = "1234567890abcdef1234567890abcdef"

    def packet(self):
        payload = b"\x00\xff\x0a\x80"
        header = struct.pack("<IIHHHH", 0, 12345, 65535, len(payload), 1, 3)
        crc = zlib.crc32(payload, zlib.crc32(header))
        return (
            b"LCAR"
            + self.nonce.encode()
            + b"LCR1"
            + header
            + struct.pack("<I", crc)
            + payload
        )

    def markers(self):
        begin = f"LC3_RX_BEGIN version=1 nonce={self.nonce} count=1 bytes=4 dropped=0 oversize=0 expired=0".encode()
        end = f"LC3_RX_END nonce={self.nonce} count=1".encode()
        return begin, end

    def decode(self, raw):
        uart = b"uart:~$ " + b"\r\n".join(self.markers()) + b"\r\n"
        return parse_receiver(receiver_export(uart, raw, self.nonce), self.nonce)

    def test_splice_rejects_reordered_duplicate_and_mixed_uart_records(self):
        begin, end = self.markers()
        for lines in (
            (end, begin),
            (begin + end,),
            (begin, b"LC3_RX_BEGIN", end),
            (begin, end, b"LC3_RX_END"),
            (begin, b"LC3_RX i=0 slot=1", end),
        ):
            with self.subTest(lines=lines), self.assertRaises(CorpusError):
                receiver_export(b"\r\n".join(lines), self.packet(), self.nonce)

    def test_binary_packet_survives_full_encoded_boundary(self):
        records = self.decode(self.packet())
        self.assertEqual(
            records,
            [
                {
                    "slot": 1,
                    "sequence": 65535,
                    "flags": 3,
                    "timestamp": 12345,
                    "payload": b"\x00\xff\x0a\x80",
                }
            ],
        )

    def test_truncation_corruption_replay_and_wrong_nonce_rejected(self):
        packet = self.packet()
        for length in range(len(packet)):
            with self.subTest(length=length), self.assertRaises(CorpusError):
                self.decode(packet[:length])
        for offset in range(len(packet)):
            bad = bytearray(packet)
            bad[offset] ^= 0x80
            with self.subTest(offset=offset), self.assertRaises(CorpusError):
                self.decode(bytes(bad))
        with self.assertRaises(CorpusError):
            self.decode(packet + packet[36:])
        with self.assertRaises(CorpusError):
            rtt_rows(packet, "bad")


if __name__ == "__main__":
    unittest.main()
