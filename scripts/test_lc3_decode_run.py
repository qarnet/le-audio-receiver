"""Real process/encoded-output boundary tests, not codec acceptance fixtures."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class NativeProcessCLI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def executable(self, behavior):
        path = self.root / "protocol-peer"
        path.write_text(
            f"#!{sys.executable}\n"
            + """
import os, struct, sys, time, subprocess
data = sys.stdin.buffer.read()
magic, us, channels, octets, count, control = struct.unpack('<4s5I', data[:24])
samples = us * 48000 // 1000000 * 2
output = int(os.environ['LC3_OUTPUT_FD'])
trace = int(os.environ['LC3_TRACE_FD'])
"""
            + behavior
            + """
os.write(output, bytes(count * samples * 2))
for i in range(count):
    os.write(trace, struct.pack('<II', i, samples))
print(f'LC3_RESULT blocks={count} samples={count*samples} total={count*channels} plc={plc} errors=0', flush=True)
"""
        )
        path.chmod(0o700)
        return path

    def argv(self, executable, timeout="3"):
        return [
            sys.executable,
            str(ROOT / "scripts/lc3_decode_compare.py"),
            "--executable",
            str(executable),
            "--output",
            str(self.root / "results"),
            "--root",
            str(ROOT / "tests/fixtures/lc3_reference"),
            "--source",
            "syn.silence_aligned",
            "--timeout",
            timeout,
        ]

    def run_peer(self, behavior, timeout="3"):
        return subprocess.run(
            self.argv(self.executable(behavior), timeout),
            capture_output=True,
            timeout=15,
        )

    def attempt(self):
        return next((self.root / "results").glob("*--attempt"))

    def test_subset_report_and_exact_encoded_events(self):
        result = self.run_peer("plc = 0\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.root / "results/result.json").read_text())
        self.assertFalse(report["full_matrix"])
        self.assertEqual(report["selected_case_count"], 2)
        self.assertEqual(report["counts"]["passed"], 2)
        attempt = json.loads((self.attempt() / "attempt.json").read_text())
        self.assertEqual(attempt["statistics"]["plc_frames"], 0)

    def test_valid_silence_concealed_is_not_accepted(self):
        result = self.run_peer("plc = 1\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"PLC/error/frame counts", result.stderr)
        report = json.loads((self.root / "results/result.json").read_text())
        self.assertFalse(report["passed"])
        self.assertEqual(
            [r["status"] for r in report["cases"]], ["execution_error", "not_run"]
        )
        self.assertGreater((self.attempt() / "actual.pcm").stat().st_size, 0)

    def test_nonzero_exit_retains_partial_pcm_and_diagnostics(self):
        result = self.run_peer(
            "os.write(output, b'abcd')\nprint('specific failure', flush=True)\nsys.exit(9)\n"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.attempt() / "actual.pcm").read_bytes(), b"abcd")
        self.assertIn(b"specific failure", (self.attempt() / "stdout.log").read_bytes())
        self.assertEqual(
            json.loads((self.attempt() / "attempt.json").read_text())["returncode"], 9
        )

    def test_warning_retained_and_rejected(self):
        result = self.run_peer(
            "plc = 0\nprint('WARNING: unexpected runtime condition', flush=True)\n"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"WARNING:", (self.attempt() / "stdout.log").read_bytes())

    def test_same_pcm_wrong_event_partition_rejected(self):
        result = self.run_peer("plc = 0\nsamples //= 2\ncount *= 2\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"event", result.stderr)

    def test_timeout_retains_partial_evidence(self):
        result = self.run_peer(
            "os.write(output, b'abcd')\nprint('waiting', flush=True)\ntime.sleep(60)\n",
            "0.3",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"timeout", result.stderr)
        self.assertEqual((self.attempt() / "actual.pcm").read_bytes(), b"abcd")

    def test_diagnostic_budget_failure(self):
        result = self.run_peer(
            "sys.stdout.write('x' * 100000)\nsys.stdout.flush()\nplc = 0\n"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertLessEqual((self.attempt() / "stdout.log").stat().st_size, 65537)

    def test_sigterm_cleans_owned_process_and_keeps_terminal_accounting(self):
        pid_path = self.root / "child.pid"
        behavior = (
            f"open({str(pid_path)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n"
        )
        peer = self.executable(behavior)
        proc = subprocess.Popen(
            self.argv(peer), stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        try:
            deadline = time.monotonic() + 5
            while not pid_path.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(pid_path.exists())
            child = int(pid_path.read_text())
            proc.terminate()
            proc.communicate(timeout=5)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(Path(f"/proc/{child}").exists())
            report = json.loads((self.root / "results/result.json").read_text())
            self.assertEqual(report["status"], "cancelled")
            self.assertEqual(
                json.loads((self.attempt() / "attempt.json").read_text())["status"],
                "cancelled",
            )
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
