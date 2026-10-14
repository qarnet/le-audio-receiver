"""Actual encoded stereo WAV measurement controls, not analog qualification."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from relative_audio import measure
from lc3_reference import CorpusError


def wav(samples):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setnchannels(2)
        writer.setsampwidth(2)
        writer.setframerate(48000)
        writer.writeframes(np.asarray(samples, dtype="<i2").tobytes())
    return stream.getvalue()


class RelativeMeasurements(unittest.TestCase):
    def signal(self):
        index = np.arange(96000)
        data = np.zeros((96000, 2), dtype=np.int16)
        active = index[12000:72000]
        data[12000:72000, 0] = np.rint(
            500 * np.sin(2 * np.pi * 997 * active / 48000)
        ).astype(np.int16)
        data[12000:72000, 1] = np.rint(
            350 * np.sin(2 * np.pi * 1601 * active / 48000)
        ).astype(np.int16)
        return data

    def test_expected_carriers_and_swapped_mapping(self):
        data = self.signal()
        report = measure(wav(data))
        self.assertTrue(
            all(c["declared_carrier_dominates_opposite"] for c in report["channels"])
        )
        self.assertFalse(report["qualified"])
        self.assertAlmostEqual(
            report["channels"][0]["carriers"][0][
                "estimated_hz_under_nominal_adc_clock"
            ],
            997,
            delta=0.1,
        )
        self.assertAlmostEqual(
            report["channels"][1]["carriers"][1][
                "estimated_hz_under_nominal_adc_clock"
            ],
            1601,
            delta=0.1,
        )
        swapped = measure(wav(data[:, ::-1]))
        self.assertFalse(
            any(c["declared_carrier_dominates_opposite"] for c in swapped["channels"])
        )

    def test_silence_loss_duplicate_rails_and_truncation_observable(self):
        silence = measure(wav(np.zeros((48000, 2), dtype=np.int16)))
        self.assertFalse(
            any(c["declared_carrier_dominates_opposite"] for c in silence["channels"])
        )
        self.assertTrue(all(c["whole_rms_counts"] == 0 for c in silence["channels"]))
        data = self.signal()
        data[:, 1] = data[:, 0]
        duplicate = measure(wav(data))
        self.assertFalse(
            duplicate["channels"][1]["declared_carrier_dominates_opposite"]
        )
        data[:, 1] = 0
        lost = measure(wav(data))
        self.assertEqual(lost["channels"][1]["whole_rms_counts"], 0)
        data[0] = (32767, -32768)
        rails = measure(wav(data))
        self.assertEqual([c["rail_samples"] for c in rails["channels"]], [1, 1])
        with self.assertRaises(CorpusError):
            measure(wav(data)[:-4])

    def test_public_cli_preserves_existing_measurements(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "capture.wav").write_bytes(wav(self.signal()))
            command = [
                sys.executable,
                str(Path(__file__).with_name("relative_audio.py")),
                "--wav",
                str(root / "capture.wav"),
                "--output",
                str(root / "result.json"),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            original = (root / "result.json").read_bytes()
            self.assertFalse(json.loads(original)["qualified"])
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((root / "result.json").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
