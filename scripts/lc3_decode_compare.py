#!/usr/bin/env python3
"""Finite real-production decode against sealed independent full-block PCM.

SPDX-License-Identifier: MIT
Custom regression limits, not normative conformance. No fitted delay or gain.
"""

import argparse
from array import array
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from lc3_decode_run import NativeRunError, run as decode
from lc3_decode_build import identity as build_identity

from lc3_reference import (
    CorpusError,
    member,
    pcm_wav,
    require,
    sha256,
    validate_reference,
    validate_sources,
)

# LCD1 control selectors in tests/native/lc3_decode/src/main.c. The direct
# path isolates the linked codec in the same binary as the production paths.
NATIVE_MODES = {"decoder": 0, "direct": 2, "session": 3}


def samples(raw):
    require(len(raw) % 2 == 0, "partial S16 word")
    result = array("h")
    result.frombytes(raw)
    if sys.byteorder != "little":
        result.byteswap()
    return result


def compare(actual, expected):
    require(
        len(actual) == len(expected) and len(actual) > 0, "PCM sample extent mismatch"
    )
    squared, maximum, first = 0, 0, None
    for i, (a, b) in enumerate(zip(actual, expected)):
        difference = abs(a - b)
        squared += difference * difference
        maximum = max(maximum, difference)
        if difference and first is None:
            first = i
    rms = math.sqrt(squared / len(actual)) / 32768
    # k=14: (32768 * 2^-13 / sqrt(12))^2 = 4/3.
    # Use integer comparisons; reporting round-off never changes acceptance.
    passed = 3 * squared <= 4 * len(actual) and maximum * 100000 <= 148 * 32768
    # Quantitative error allowance must not permit noise on declared silence.
    silence_ok = any(expected) or not any(actual)
    return {
        "passed": passed and silence_ok,
        "samples": len(actual),
        "sum_squared_error": squared,
        "max_abs_error": maximum,
        "normalized_mad": maximum / 32768,
        "normalized_rms": rms,
        "rms_db": 20 * math.log10(rms) if rms else None,
        "zero_error": squared == 0,
        "first_difference_sample": first,
        "silence_ok": silence_ok,
    }


def frame_errors(actual, expected, width):
    """Localize the residual on the original timeline. Only compare() scores it."""
    require(
        len(actual) == len(expected) and len(actual) % width == 0,
        "partial diagnostic frame",
    )
    frames = []
    for start in range(0, len(actual), width):
        squared, maximum, peak = 0, 0, None
        for i in range(start, start + width):
            delta = abs(actual[i] - expected[i])
            squared += delta * delta
            if delta > maximum:
                maximum, peak = delta, i
        frames.append(
            {
                "sum_squared_error": squared,
                "max_abs_error": maximum,
                "peak_sample": peak,
            }
        )
    return frames


def execute(args):
    deadline = time.monotonic() + args.budget
    require(
        math.isfinite(args.budget) and 0 < args.budget <= 3600,
        "invalid whole-run budget",
    )
    require(
        args.check_pcm is not None or args.executable.is_file(),
        "missing decoder executable",
    )
    require(args.output.parent.is_dir(), "missing output parent")
    require(
        not args.output.resolve().is_relative_to(args.root.resolve()),
        "DUT output must remain outside reference corpus",
    )
    # Validation completes before creating output or executing the DUT.
    _, resources = validate_sources(args.root)
    reference = validate_reference(args.root, resources)
    cases = reference["cases"]
    if args.source:
        cases = [c for c in cases if c["source_id"] == args.source]
        require(cases, "unknown source")
    if args.profile:
        cases = [c for c in cases if c["profile"] == args.profile]
    if args.check_pcm:
        require(
            args.source and args.profile and len(cases) == 1,
            "PCM analysis requires exactly one source/profile",
        )
    args.output.mkdir()  # Exclusive. Failed runs and raw PCM remain available.
    report = {
        "schema_version": 1,
        "scope": "linked liblc3 diagnostic"
        if args.mode == "direct" and not args.check_pcm
        else "native production decoder custom regression",
        "boundary": "untrimmed S16 before volume/ASRC, zero fitted shift/gain",
        "limits": {
            "rms_squared_s16": "4/3",
            "normalized_mad": "0.00148",
            "source": "Bluetooth v1.0.8 conformanceCheck.py k=14 defaults",
        },
        "executable_sha256": sha256(args.executable.read_bytes())
        if args.executable
        else None,
        "execution": "analysis_only" if args.check_pcm else args.mode,
        "build_identity": build_identity(args.executable) if args.executable else None,
        "scorer_sha256": sha256(Path(__file__).read_bytes()),
        "reference_index_sha256": sha256(
            (args.root / "reference-index.json").read_bytes()
        ),
        "cases": [
            {
                "source_id": c["source_id"],
                "profile": c["profile"],
                "frame_count": c["frame_count"],
                "status": "not_run",
                "passed": False,
            }
            for c in cases
        ],
        "selected_case_count": len(cases),
        "full_matrix": len(cases) == len(reference["cases"]),
        "status": "incomplete",
        "passed": False,
    }
    result_path = args.output / "result.json"

    def save():
        report["counts"] = {
            name: sum(c["status"] == name for c in report["cases"])
            for name in (
                "passed",
                "numerical_failure",
                "execution_error",
                "cancelled",
                "running",
                "not_run",
            )
        }
        temporary = result_path.with_suffix(".json.next")
        temporary.write_text(json.dumps(report, indent=2) + "\n")
        os.replace(temporary, result_path)

    save()
    for case, row in zip(cases, report["cases"]):
        name = case["profile"] + "--" + case["source_id"]
        payload = member(args.root, case["frames"]["path"]).read_bytes()
        oracle = pcm_wav(member(args.root, case["pcm_full"]["path"]).read_bytes())[
            "pcm"
        ]
        try:
            row["status"] = "running"
            save()
            require(time.monotonic() < deadline, "whole-run budget exhausted")
            if args.check_pcm:
                actual, log = (
                    args.check_pcm.read_bytes(),
                    b"Analysis only; no DUT execution\n",
                )
            else:
                actual, log = decode(
                    args.executable,
                    payload,
                    reference["profiles"][case["profile"]]["frame_us"],
                    1,
                    case["octets_per_frame"],
                    case["frame_count"],
                    NATIVE_MODES[args.mode],
                    evidence=args.output / (name + "--attempt"),
                    timeout=min(args.timeout, deadline - time.monotonic()),
                )
            (args.output / (name + ".pcm")).write_bytes(actual)
            (args.output / (name + ".log")).write_bytes(log)
            stereo = samples(actual)
            require(
                stereo[::2] == stereo[1::2], "mono output channel duplication failed"
            )
            channel, expected = stereo[::2], samples(oracle)
            metrics = compare(channel, expected)
            width = case["samples_per_frame"]
            diagnostics = args.output / (name + "--frame-errors.json")
            diagnostics.write_text(
                json.dumps(frame_errors(channel, expected, width), indent=2) + "\n"
            )
            row.update(
                {
                    "samples_per_frame": width,
                    "frame_errors": diagnostics.name,
                    "payload_sha256": sha256(payload),
                    "reference_pcm_sha256": sha256(oracle),
                    "actual_pcm_sha256": sha256(actual),
                    "status": "passed" if metrics["passed"] else "numerical_failure",
                    **metrics,
                }
            )
        except (CorpusError, OSError) as error:
            row.update(status="execution_error", error=str(error), passed=False)
            if isinstance(error, NativeRunError):
                row["attempt"] = error.attempt
                if error.attempt["status"] == "cancelled":
                    row["status"] = "cancelled"
            report["status"] = row["status"]
            save()
            raise
        save()
        print(
            f"{name}: {'PASS' if metrics['passed'] else 'FAIL'} "
            f"MAD={metrics['max_abs_error']} RMS={metrics['normalized_rms']:.9g}"
        )
    report["passed"] = all(c["passed"] for c in report["cases"])
    report["status"] = "complete"
    save()
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=Path("tests/fixtures/lc3_reference")
    )
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--executable", type=Path)
    inputs.add_argument(
        "--check-pcm", type=Path, help="Analyze existing stereo S16 PCM only"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--source", help="One indexed source, both profiles; default all 72 cases"
    )
    parser.add_argument("--profile", choices=("10ms", "7p5ms"))
    parser.add_argument("--mode", choices=NATIVE_MODES, default="decoder")
    parser.add_argument(
        "--timeout", type=float, default=30, help="Per-case execution budget, seconds"
    )
    parser.add_argument(
        "--budget", type=float, default=300, help="Whole-run budget, seconds"
    )
    args = parser.parse_args()
    try:
        return execute(args)
    except (CorpusError, OSError, subprocess.TimeoutExpired) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
