"""Real process containment and pre-action refusal at private target boundaries."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path
import unittest

from sqam_target_matrix import command, verify_child
from lc3_reference import CorpusError, sha256


class MatrixProcessBoundary(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_exit_status_logs_and_exclusive_output(self):
        log = self.root / "child.log"
        self.assertEqual(
            command(
                [
                    sys.executable,
                    "-c",
                    "print('retained child output'); raise SystemExit(7)",
                ],
                log,
                5,
            ),
            7,
        )
        before = log.read_bytes()
        self.assertIn(b"retained child output", before)
        with self.assertRaises(FileExistsError):
            command([sys.executable, "-c", "print('replacement')"], log, 5)
        self.assertEqual(log.read_bytes(), before)

    def test_child_manifest_rehash_and_exact_inventory(self):
        result = self.root / "result.json"
        uart = self.root / "uart.log"
        result.write_bytes(b'{"status":"complete"}')
        uart.write_bytes(b"raw transcript")
        (self.root / "MANIFEST.md").write_text("retained readable manifest")
        manifest = self.root / "SHA256SUMS"
        manifest.write_text(
            "".join(
                f"{sha256(path.read_bytes())}  {path.name}\n" for path in (result, uart)
            )
        )
        self.assertEqual(verify_child(self.root), sha256(manifest.read_bytes()))
        uart.write_bytes(b"changed transcript")
        with self.assertRaisesRegex(CorpusError, "artifact drift"):
            verify_child(self.root)
        uart.write_bytes(b"raw transcript")
        extra = self.root / "unaccounted"
        extra.write_bytes(b"new artifact")
        with self.assertRaisesRegex(CorpusError, "inventory"):
            verify_child(self.root)

    def test_timeout_stops_real_descendant_activity(self):
        heartbeat = self.root / "heartbeat"
        child = (
            "import time; from pathlib import Path; p=Path("
            + repr(str(heartbeat))
            + "); f=p.open('ab', buffering=0);\nwhile True: f.write(b'x'); time.sleep(.02)"
        )
        parent = (
            "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',"
            + repr(child)
            + "]); time.sleep(30)"
        )
        with self.assertRaises(subprocess.TimeoutExpired):
            command([sys.executable, "-c", parent], self.root / "timeout.log", 1)
        size = heartbeat.stat().st_size
        self.assertGreater(size, 0)
        time.sleep(0.2)
        self.assertEqual(heartbeat.stat().st_size, size)

    def test_wrong_board_build_refused_before_hardware_or_result_creation(self):
        build = self.root / "build"
        (build / "zephyr").mkdir(parents=True)
        (build / "zephyr/.config").write_text(
            'CONFIG_SOC_NRF54L15_CPUAPP=y\nCONFIG_BOARD_TARGET="nrf54l15dk/nrf54l15/cpuapp"\n'
        )
        script = Path(__file__).with_name("lc3_target_run.py")
        result = subprocess.run(
            [
                sys.executable,
                str(script),
                "--execute",
                "--probe",
                "TESTSERIAL",
                "--build",
                str(build),
                "--flash-helper",
                str(self.root / "missing-helper"),
                "--output-root",
                str(self.root),
                "--run-id",
                "must-not-exist",
            ],
            capture_output=True,
            timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"diagnostic must be CPUAPP-only", result.stderr)
        self.assertFalse((self.root / "must-not-exist").exists())


if __name__ == "__main__":
    unittest.main()
