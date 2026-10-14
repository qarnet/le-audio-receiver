#!/usr/bin/env python3
"""Independent direct-sum 10ms IMDCT diagnosis, conditioned on observed spectrum/window.

Not an independent whole-codec golden or normative conformance verdict.
SPDX-License-Identifier: MIT
"""

import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np

from lc3_decode_compare import compare
from lc3_decode_run import run
from lc3_reference import (
    json_file,
    member,
    pcm_wav,
    require,
    sha256,
    validate_reference,
    validate_sources,
)


def parse(data, count):
    require(type(count) is int and 0 < count <= 10000, "invalid synthesis frame count")
    require(
        len(data) <= 4_194_304 and len(data) >= 16 + 780 * 4,
        "invalid synthesis trace extent",
    )
    magic, n, delayed, window_count = struct.unpack_from("<4sIII", data)
    require(
        magic in (b"MDI1", b"MDI2") and (n, delayed, window_count) == (480, 300, 780),
        "unsupported synthesis trace",
    )
    window = np.frombuffer(data, dtype="<f4", count=780, offset=16).astype(np.float64)
    require(np.all(np.isfinite(window)), "nonfinite synthesis window")
    offset, rows = 16 + 780 * 4, []
    for ordinal in range(count):
        sns = None
        if magic == b"MDI2":
            require(offset + 3568 <= len(data), "truncated SNS frame")
            require(
                struct.unpack_from("<4sI", data, offset) == (b"SFR1", ordinal),
                "SNS record order mismatch",
            )
            offset += 8
            side = struct.unpack_from("<8i", data, offset)
            offset += 32
            cb = np.frombuffer(data, dtype="<f4", count=16, offset=offset).astype(
                np.float64
            )
            offset += 64
            gain = struct.unpack_from("<f", data, offset)[0]
            offset += 4
            limits = np.frombuffer(data, dtype="<i4", count=65, offset=offset).copy()
            offset += 260
            before_sns = np.frombuffer(
                data, dtype="<f4", count=400, offset=offset
            ).astype(np.float64)
            offset += 1600
            after_sns = np.frombuffer(
                data, dtype="<f4", count=400, offset=offset
            ).astype(np.float64)
            offset += 1600
            require(
                np.all(np.isfinite(cb))
                and math.isfinite(gain)
                and gain > 0
                and np.all(np.isfinite(before_sns))
                and np.all(np.isfinite(after_sns)),
                "nonfinite SNS capture",
            )
            require(
                limits[0] == 0 and limits[-1] == 400 and np.all(np.diff(limits) > 0),
                "invalid SNS band limits",
            )
            sns = (side, cb, gain, limits, before_sns, after_sns)
        require(offset + 8 + 1560 * 4 <= len(data), "truncated synthesis frame")
        require(
            struct.unpack_from("<4sI", data, offset) == (b"MFR1", ordinal),
            "synthesis record order mismatch",
        )
        offset += 8
        arrays = []
        for length in (480, 300, 480, 300):
            values = np.frombuffer(
                data, dtype="<f4", count=length, offset=offset
            ).astype(np.float64)
            require(np.all(np.isfinite(values)), "nonfinite synthesis samples")
            arrays.append(values)
            offset += length * 4
        rows.append(tuple(arrays) + (sns,))
    require(offset == len(data), "extra synthesis data/frame")
    return window, rows


@lru_cache(maxsize=1)
def matrix():
    n = np.arange(960, dtype=np.float64) + 0.5 + 240
    k = np.arange(480, dtype=np.float64) + 0.5
    result = math.sqrt(2 / 480) * np.cos(math.pi / 480 * n[:, None] * k[None, :])
    result.flags.writeable = False
    return result


def synthesize(spectrum, history, window):
    require(
        len(spectrum) == 480 and len(history) == 300 and len(window) == 780,
        "invalid independent synthesis geometry",
    )
    transform = matrix() @ np.asarray(spectrum, dtype=np.float64)
    # Spec analysis window ends with 180 zeros; reverse the whole 960-entry
    # window for synthesis. Google binary32 coefficients are promoted exactly,
    # not claimed as an independently generated normative binary64 window.
    full_window = np.concatenate((window, np.zeros(180)))
    weighted = full_window[::-1] * transform
    output = weighted[180:660].copy()
    output[:300] += history
    return output, weighted[660:960].copy()


def s16(values):
    rounded = np.sign(values) * np.floor(np.abs(values) + 0.5)
    return np.clip(rounded, -32768, 32767).astype("<i2")


def metrics(actual, expected, units="S16-scale time-domain float"):
    difference = np.asarray(actual) - np.asarray(expected)
    return {
        "max_abs": float(np.max(np.abs(difference))),
        "rms": float(np.sqrt(np.mean(difference**2))),
        "units": units,
    }


def ball_count(dimensions, radius):
    if radius < 0:
        return 0
    # Count signed integer lattice points inside an L1 ball. Independent
    # binomial expression, not Google's stored MPVQ offset table.
    return sum(
        2**nonzero * math.comb(dimensions, nonzero) * math.comb(radius, nonzero)
        for nonzero in range(min(dimensions, radius) + 1)
    )


def pulses(dimensions, total, index, negative):
    require(
        type(index) is int and index >= 0 and negative in (0, 1),
        "invalid MPVQ index/sign",
    )
    count = sum(
        2 ** (r - 1) * math.comb(dimensions, r) * math.comb(total - 1, r - 1)
        for r in range(1, min(dimensions, total) + 1)
    )
    require(index < count, "MPVQ index outside lattice")
    result = []
    for remaining_dimensions in range(dimensions - 1, -1, -1):
        remaining = max(
            k
            for k in range(total + 1)
            if ball_count(remaining_dimensions, k - 1) <= index
        )
        value = total - remaining
        index -= ball_count(remaining_dimensions, remaining - 1)
        result.append(-value if negative else value)
        total = remaining
        if value:
            negative, index = index % 2, index // 2
    require(total == 0 and index == 0, "MPVQ terminal mismatch")
    return np.asarray(result, dtype=np.float64)


def independent_sns(capture):
    side, cb, gain, limits, before, _ = capture
    lf, hf, shape, gain_index, index_a, sign_a, index_b, sign_b = side
    require(
        0 <= lf < 32
        and 0 <= hf < 32
        and 0 <= shape < 4
        and 0 <= gain_index < (2, 4, 4, 8)[shape],
        "invalid SNS side data",
    )
    vector = pulses(10 if shape < 2 else 16, (10, 10, 8, 6)[shape], index_a, sign_a)
    if shape == 0:
        vector = np.concatenate((vector, pulses(6, 1, index_b, sign_b)))
    elif shape == 1:
        vector = np.concatenate((vector, np.zeros(6)))
    vector /= math.sqrt(float(np.dot(vector, vector)))
    n, k = np.arange(16), np.arange(16)
    dct = np.cos(math.pi / 16 * (n[:, None] + 0.5) * k[None, :]) * math.sqrt(2 / 16)
    dct[:, 0] = 0.25
    scale = cb + gain * (dct @ vector)
    interpolated = [scale[0], scale[0]]
    for left, right in zip(scale, scale[1:]):
        interpolated.extend(
            left + fraction * (right - left)
            for fraction in (0.125, 0.375, 0.625, 0.875)
        )
    interpolated.extend(
        scale[-1] + fraction * (scale[-1] - scale[-2]) for fraction in (0.125, 0.375)
    )
    output = np.empty(400)
    for band, exponent in enumerate(interpolated):
        output[limits[band] : limits[band + 1]] = before[
            limits[band] : limits[band + 1]
        ] * math.exp2(float(exponent))
    return output


def execute(args):
    _, resources = validate_sources(args.corpus)
    reference = validate_reference(args.corpus, resources)
    cases = [
        case
        for case in reference["cases"]
        if case["source_id"] == args.source and case["profile"] == "10ms"
    ]
    require(len(cases) == 1, "unknown/ambiguous diagnostic source")
    case = cases[0]
    args.output.mkdir()
    payload = member(args.corpus, case["frames"]["path"]).read_bytes()
    ordinary, _ = run(
        args.ordinary,
        payload,
        10000,
        1,
        120,
        case["frame_count"],
        evidence=args.output / "ordinary",
    )
    observed, _ = run(
        args.instrumented,
        payload,
        10000,
        1,
        120,
        case["frame_count"],
        evidence=args.output / "instrumented",
        stage_budget=4_194_304,
    )
    require(observed == ordinary, "passthrough synthesis observer changed public PCM")
    window, rows = parse(
        (args.output / "instrumented/synthesis.bin").read_bytes(), case["frame_count"]
    )
    independent_history = np.zeros(300)
    single, continuous, actual, single_state_errors, sns_errors, sns_outputs = (
        [],
        [],
        [],
        [],
        [],
        [],
    )
    sns_history = np.zeros(300)
    for spectrum, before, after_pcm, after_history, sns in rows:
        one, next_one = synthesize(spectrum, before, window)
        complete, independent_history = synthesize(
            spectrum, independent_history, window
        )
        single.append(one)
        continuous.append(complete)
        actual.append(after_pcm)
        single_state_errors.append(metrics(next_one, after_history))
        if sns is not None:
            reconstructed = independent_sns(sns)
            require(
                np.array_equal(sns[-1], spectrum[:400]) and not np.any(spectrum[400:]),
                "SNS-to-MDCT capture boundary mismatch",
            )
            sns_errors.append(
                metrics(reconstructed, sns[-1], "decoded spectral coefficient")
            )
            result, sns_history = synthesize(
                np.concatenate((reconstructed, np.zeros(80))), sns_history, window
            )
            sns_outputs.append(result)
    single, continuous, actual = map(np.concatenate, (single, continuous, actual))
    actual_pcm = np.frombuffer(observed, dtype="<i2").reshape((-1, 2))
    # Isolation uses the real documented binary32 store arithmetic: its half
    # addition itself rounds in binary32 before the integer cast. Independent
    # double synthesis below retains mathematical nearest-half-away conversion.
    values32 = actual.astype(np.float32)
    adjusted32 = values32 + np.where(values32 >= 0, np.float32(0.5), np.float32(-0.5))
    stored32 = np.clip(np.trunc(adjusted32), -32768, 32767).astype("<i2")
    require(
        np.array_equal(stored32, actual_pcm[:, 0])
        and np.array_equal(actual_pcm[:, 0], actual_pcm[:, 1]),
        "unobserved postfilter/store differs from captured synthesis",
    )
    vendor = pcm_wav(member(args.corpus, case["pcm_full"]["path"]).read_bytes())["pcm"]
    vendor_samples = np.frombuffer(vendor, dtype="<i2").tolist()
    normal_samples = actual_pcm[:, 0].tolist()
    independent_pcm = s16(continuous)
    (args.output / "independent-synthesis.pcm").write_bytes(independent_pcm.tobytes())
    report = {
        "schema_version": 1,
        "source_id": args.source,
        "profile": "10ms",
        "passthrough_pcm_identical": True,
        "captured_pre_store_matches_pcm": True,
        "window_sha256": sha256(window.astype("<f4").tobytes()),
        "single_call_arithmetic": metrics(actual, single),
        "continuous_independent_arithmetic": metrics(actual, continuous),
        "per_frame_overlap_errors": single_state_errors,
        "normal_vs_reference": compare(normal_samples, vendor_samples),
        "double_synthesis_vs_reference": compare(
            independent_pcm.tolist(), vendor_samples
        ),
        "double_synthesis_vs_normal": compare(independent_pcm.tolist(), normal_samples),
        "scope": "independent IMDCT/overlap arithmetic conditioned on Google spectrum and binary32 window; no whole-codec qualification",
    }
    if sns_outputs:
        sns_samples = s16(np.concatenate(sns_outputs))
        report["independent_SNS_per_frame_errors"] = sns_errors
        report["double_SNS_synthesis_vs_reference"] = compare(
            sns_samples.tolist(), vendor_samples
        )
        report["double_SNS_synthesis_vs_normal"] = compare(
            sns_samples.tolist(), normal_samples
        )
        report["scope"] = (
            "independent SNS/IMDCT arithmetic conditioned on decoded side information, Google codebooks/window and pre-SNS spectrum; no whole-codec qualification"
        )
    (args.output / "result.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ordinary", type=Path, required=True)
    parser.add_argument("--instrumented", type=Path, required=True)
    parser.add_argument(
        "--corpus", type=Path, default=Path("tests/fixtures/lc3_reference")
    )
    parser.add_argument("--source", default="syn.tone_1000hz")
    parser.add_argument("--output", type=Path, required=True)
    return execute(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
