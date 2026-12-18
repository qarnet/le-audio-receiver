"""Encoded PB-044 spectral controls independent of the external table archive."""

import math
import unittest

import numpy as np

from lc3_reference import CorpusError
from lc3_spectral_check import score, spectrum, tns


class SpectralDiagnosis(unittest.TestCase):
    def test_signed_pair_residuals_and_band_limited_noise(self):
        # A minimal model with symbol 9 in [576, 640) of 1024. The first
        # byte 0x94 selects magnitudes (1, 2). The side stream transmits NB,
        # one pair, unity global gain, no filters or pitch, and noise index 7.
        model = [*range(0, 961, 64), 992, 1024]
        for width, gain, stop, start in ((120, 149, 80, 24), (90, 144, 60, 18)):
            with self.subTest(width=width):
                lookup = {512 if width == 120 else 0: 0}
                table = {"lookup": lookup, "spec": [model]}
                # Sign bits 1,0 then residual bits 0,1. The all-zero SNS
                # fields select regular LF-only shape, no pulses in group B.
                side = (gain << 12) | (7 << 60) | (0b1001 << 63)
                frame = b"\x94" + side.to_bytes(width - 1, "big")
                x, filters, boundary, fields = spectrum(frame, table)
                self.assertEqual(boundary, stop)
                self.assertEqual(filters, [[]])
                self.assertEqual(fields, (0, 0, 1, 0, 0, 0, 0, 0))
                np.testing.assert_array_equal(x[:2], [-1.3125, 2.3125])
                self.assertFalse(np.any(x[2:start]))
                self.assertTrue(np.all(abs(x[start:stop]) == 1 / 16))
                self.assertFalse(np.any(x[stop:]))
                # Seed = 2 from the integer pair, so the first fill is positive.
                self.assertEqual(x[start], 1 / 16)
                for bit in (11, 12 + 8 + 1):
                    bad = b"\x94" + (side | (1 << bit)).to_bytes(width - 1, "big")
                    with self.assertRaises(CorpusError):
                        spectrum(bad, table)

    def test_tns_carries_state_across_bands_but_not_frames(self):
        x = np.zeros(400)
        x[199] = 100
        for q15 in (False, True):
            output = tns(x, [[1], [2]], 400, q15)
            coefficient = math.sin(2 * math.pi / 17)
            if q15:
                coefficient = round(coefficient * 32768) / 32768
            self.assertAlmostEqual(output[200], -100 * coefficient)
            self.assertAlmostEqual(output[201], 100 * coefficient**2)
            self.assertFalse(np.any(tns(np.zeros(400), [[1], [2]], 400, q15)))

    def test_s16_subtraction_does_not_wrap_or_hide_silence_noise(self):
        actual = np.array([32767], dtype="<i2")
        expected = np.array([-32768], dtype="<i2")
        self.assertEqual(score(actual, expected)["peak_s16"], 65535)
        self.assertFalse(score(np.array([1]), np.array([0]))["passed"])
        with self.assertRaises(CorpusError):
            score(actual, expected[:0])


if __name__ == "__main__":
    unittest.main()
