#!/usr/bin/env python3
"""Independent post-volume/ASRC words conditioned on declared input/control history.

Uses global rational source coordinates, not DUT state, PCM or phase imports.
Not a controller, I2S submission, physical FLPR, freshness or analog verdict.
SPDX-License-Identifier: MIT
"""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import struct
import sys

from lc3_reference import integer, json_file, require, sha256

Q = 1 << 32
MAX_FRAMES = 192000


def nearest(value):
    magnitude = abs(value)
    rounded = (2 * magnitude.numerator + magnitude.denominator) // (
        2 * magnitude.denominator
    )
    return -rounded if value < 0 else rounded


def scaled(value, volume, muted):
    if muted:
        return 0
    product = value * volume
    return -(abs(product) // 255) if product < 0 else product // 255


def predict(signal, blocks, input_rate, output_rate):
    integer(input_rate, "input rate", 1, 192000)
    integer(output_rate, "output rate", 1, 192000)
    require(0 < len(signal) <= MAX_FRAMES, "oracle input extent outside budget")
    require(blocks and len(blocks) <= MAX_FRAMES, "invalid block inventory")
    nominal = nearest(Fraction(input_rate * Q, output_rate))
    history, available, position, output, rows = [], 0, Fraction(0), [], []
    for ordinal, block in enumerate(blocks):
        require(
            isinstance(block, dict)
            and set(block) == {"frames", "ppm", "volume", "muted"},
            "unknown/missing block history field",
        )
        frames = integer(block["frames"], "block frames", 1, 480)
        ppm = integer(block["ppm"], "ppm", -3000, 3000)
        volume = integer(block["volume"], "volume", 0, 255)
        require(type(block["muted"]) is bool, "invalid mute state")
        require(available + frames <= len(signal), "history exceeds input extent")
        for frame in signal[available : available + frames]:
            require(len(frame) == 2, "input is not stereo")
            history.append(
                tuple(
                    scaled(
                        integer(v, "S16 sample", -32768, 32767), volume, block["muted"]
                    )
                    for v in frame
                )
            )
        available += frames
        step = Fraction(nominal + nearest(Fraction(nominal * ppm, 1000000)), Q)
        require(step > 0, "invalid quantized source step")
        first = len(output)
        while position <= available - 1:
            require(len(output) < MAX_FRAMES, "oracle output budget exhausted")
            index = position.numerator // position.denominator
            fraction = position - index
            frame = []
            for channel in (0, 1):
                value = Fraction(history[index][channel])
                if fraction:
                    value += fraction * (
                        history[index + 1][channel] - history[index][channel]
                    )
                frame.append(nearest(value))
            output.append(tuple(frame))
            position += step
        rows.append(
            {
                "block": ordinal,
                "input_frames": frames,
                "first_output_frame": first,
                "output_frames": len(output) - first,
                "ppm": ppm,
                "volume": volume,
                "muted": block["muted"],
            }
        )
    require(available == len(signal), "unaccounted input frames")
    return output, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Independent/authored stereo S16_LE PCM",
    )
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        require(args.input.stat().st_size <= MAX_FRAMES * 4, "PCM file exceeds budget")
        raw = args.input.read_bytes()
        require(len(raw) and len(raw) % 4 == 0, "invalid stereo PCM extent")
        require(args.history.stat().st_size <= 1_000_000, "history exceeds budget")
        job = json_file(args.history)
        require(
            set(job)
            == {
                "schema_version",
                "input_kind",
                "input_sha256",
                "input_rate",
                "output_rate",
                "blocks",
            }
            and job["schema_version"] == 1,
            "unsupported history schema",
        )
        require(
            job["input_kind"] in ("authored_pcm", "independent_reference_pcm"),
            "DUT observations are not independent input",
        )
        require(job["input_sha256"] == sha256(raw), "input/history identity mismatch")
        frames = [frame for frame in struct.iter_unpack("<hh", raw)]
        output, rows = predict(
            frames, job["blocks"], job["input_rate"], job["output_rate"]
        )
        pcm = b"".join(struct.pack("<hh", *frame) for frame in output)
        args.output.mkdir()
        (args.output / "expected.pcm").write_bytes(pcm)
        report = {
            "schema_version": 1,
            "input_sha256": sha256(raw),
            "history": job,
            "expected_sha256": sha256(pcm),
            "input_frames": len(frames),
            "output_frames": len(output),
            "blocks": rows,
            "scope": "conditional volume/ASRC arithmetic only; no sink/wire/controller/analog acceptance",
        }
        (args.output / "expected.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"output_frames": len(output), "scope": report["scope"]}))
        return 0
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
