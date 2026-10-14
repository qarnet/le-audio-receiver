"""Effective compiler-flag precedence for diagnostic provenance."""

import unittest

from lc3_decode_build import strict_flags


class StrictCompilerFlags(unittest.TestCase):
    def test_late_strict_flags_override_module_defaults(self):
        self.assertTrue(
            strict_flags(["-O3", "-ffast-math", "-fno-fast-math", "-ffp-contract=off"])
        )

    def test_late_relaxation_or_missing_contract_rejected(self):
        for tokens in (
            ["-fno-fast-math", "-ffp-contract=off", "-ffast-math"],
            ["-ffast-math", "-fno-fast-math", "-ffp-contract=off", "-ffast-math"],
            ["-fno-fast-math", "-ffp-contract=off", "-Ofast"],
            ["-fno-fast-math", "-ffp-contract=off", "-ffp-contract=fast"],
            ["-fno-fast-math"],
            ["-ffp-contract=off"],
        ):
            with self.subTest(tokens=tokens):
                self.assertFalse(strict_flags(tokens))


if __name__ == "__main__":
    unittest.main()
