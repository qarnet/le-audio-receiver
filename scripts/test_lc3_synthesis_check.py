"""Direct-sum basis/state arithmetic and encoded synthesis trace boundaries."""

import math
import struct
import unittest

import numpy as np

from lc3_synthesis_check import (
    parse,
    synthesize,
    s16,
    pulses,
    ball_count,
    independent_sns,
)
from lc3_reference import CorpusError


class SynthesisOracle(unittest.TestCase):
    def test_zero_basis_and_independent_overlap(self):
        window = np.ones(780)
        zero, state = synthesize(np.zeros(480), np.zeros(300), window)
        self.assertFalse(np.any(zero))
        self.assertFalse(np.any(state))
        spectrum = np.zeros(480)
        spectrum[0] = 1
        output, state = synthesize(spectrum, np.zeros(300), window)
        expected = [
            math.sqrt(2 / 480) * math.cos(math.pi / 480 * (180 + i + 0.5 + 240) * 0.5)
            for i in range(480)
        ]
        np.testing.assert_allclose(output, expected, rtol=0, atol=1e-14)
        next_output, next_state = synthesize(np.zeros(480), state, window)
        np.testing.assert_array_equal(next_output[:300], state)
        self.assertFalse(np.any(next_output[300:]))
        self.assertFalse(np.any(next_state))

    def test_7p5ms_window_and_overlap_across_two_frames(self):
        window = np.arange(636, dtype=np.float64) / 636
        spectrum = np.zeros(360)
        spectrum[1] = 1
        output, history = synthesize(spectrum, np.zeros(276), window)
        expected = [
            coefficient
            * math.sqrt(2 / 360)
            * math.cos(math.pi / 360 * (84 + i + 0.5 + 180) * 1.5)
            for i, coefficient in enumerate(reversed(window))
        ]
        np.testing.assert_allclose(output, expected[:360], rtol=0, atol=1e-14)
        tail, cleared = synthesize(np.zeros(360), history, window)
        np.testing.assert_allclose(tail[:276], expected[360:], rtol=0, atol=1e-14)
        self.assertFalse(np.any(tail[276:]))
        self.assertFalse(np.any(cleared))

    def test_7p5ms_trace_rejects_mixed_profile_and_truncation(self):
        header = struct.pack("<4sIII", b"MDI2", 360, 276, 636) + bytes(636 * 4)
        limits = [i * 300 // 64 for i in range(65)]
        sns = (
            struct.pack("<4sI8i", b"SFR1", 0, 0, 0, 3, 0, 0, 0, 0, 0)
            + struct.pack("<16f", *([-0.25] * 16))
            + struct.pack("<f65i", 1.0, *limits)
            + np.arange(300, dtype="<f4").tobytes() * 2
        )
        mdct = struct.pack("<4sI", b"MFR1", 0) + bytes(2 * 636 * 4)
        data = header + sns + mdct
        with self.assertRaises(CorpusError):
            parse(data, 1, 480)
        for malformed in (
            header[:-1],
            header + sns[:-1],
            data[:-1],
            data + b"x",
            struct.pack("<4sIII", b"MDI2", 360, 300, 636) + data[16:],
        ):
            with self.assertRaises(CorpusError):
                parse(malformed, 1, 360)
        _, rows = parse(data, 1, 360)
        np.testing.assert_array_equal(independent_sns(rows[0][-1]), np.arange(300))

    def test_store_rounding_and_saturation(self):
        self.assertEqual(
            s16(np.array([-32769, -1.5, -0.5, 0, 0.5, 1.5, 32768])).tolist(),
            [-32768, -2, -1, 0, 1, 2, 32767],
        )

    def test_encoded_extent_order_and_nonfinite_fail(self):
        header = struct.pack("<4sIII", b"MDI1", 480, 300, 780) + bytes(780 * 4)
        row = struct.pack("<4sI", b"MFR1", 0) + bytes(1560 * 4)
        window, rows = parse(header + row, 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(window), 780)
        for changed in (
            (header + row)[:-1],
            header + row + row,
            header + row.replace(b"MFR1", b"MFR2", 1),
            header + struct.pack("<4sI", b"MFR1", 2) + row[8:],
            header + row[:8] + struct.pack("<f", float("nan")) + row[12:],
        ):
            with self.subTest(size=len(changed)), self.assertRaises(CorpusError):
                parse(changed, 1)

    def test_mpvq_signed_lattice_unranking_and_limits(self):
        self.assertEqual(ball_count(2, 2), 13)
        self.assertEqual(
            [pulses(2, 2, i, 0).tolist() for i in range(4)],
            [[2, 0], [1, 1], [1, -1], [0, 2]],
        )
        for n in range(1, 5):
            for k in range(1, 4):
                count = sum(
                    2 ** (r - 1) * math.comb(n, r) * math.comb(k - 1, r - 1)
                    for r in range(1, min(n, k) + 1)
                )
                vectors = {
                    tuple(pulses(n, k, i, sign))
                    for i in range(count)
                    for sign in (0, 1)
                }
                self.assertEqual(len(vectors), count * 2)
                self.assertTrue(all(sum(abs(v) for v in row) == k for row in vectors))
                with self.assertRaises(CorpusError):
                    pulses(n, k, count, 0)

    def test_basis_cancelling_codebook_gives_identity_shaping(self):
        # Six pulses at coordinate zero normalize to unit basis zero; inverse
        # orthonormal DCT is constant 1/4. A -1/4 synthetic codebook cancels it.
        side = (0, 0, 3, 0, 0, 0, 0, 0)
        limits = np.arange(65) * 6
        limits[-1] = 400
        before = np.arange(400, dtype=np.float64)
        output = independent_sns(
            (side, np.full(16, -0.25), 1.0, limits, before, before)
        )
        np.testing.assert_array_equal(output, before)

    def test_encoded_sns_capture_version_two_and_bad_band_limits(self):
        header = struct.pack("<4sIII", b"MDI2", 480, 300, 780) + bytes(780 * 4)
        limits = list(range(0, 385, 6))
        limits[-1] = 400
        sns = (
            struct.pack("<4sI8i", b"SFR1", 0, 0, 0, 3, 0, 0, 0, 0, 0)
            + bytes(16 * 4)
            + struct.pack("<f65i", 1.0, *limits)
            + bytes(800 * 4)
        )
        mdct = struct.pack("<4sI", b"MFR1", 0) + bytes(1560 * 4)
        _, rows = parse(header + sns + mdct, 1)
        self.assertIsNotNone(rows[0][-1])
        broken = bytearray(header + sns + mdct)
        # First band boundary must be zero, not merely an increasing table.
        struct.pack_into("<i", broken, len(header) + 8 + 32 + 64 + 4, 1)
        with self.assertRaises(CorpusError):
            parse(bytes(broken), 1)


if __name__ == "__main__":
    unittest.main()
