#!/usr/bin/env python3
"""Fresh low-amplitude authored PCM and independent cold-ASRC word fixtures.

No DUT output, native encoder or vendor reference is used to generate expectations.
SPDX-License-Identifier: MIT
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

from audio_word_oracle import predict
from lc3_reference import require, sha256

DATA_BLOCKS, TAIL_BLOCKS, FRAMES = 128, 32, 480
PEAK_LIMIT = 1024


def stimulus(nonce, frames=FRAMES):
    require(
        type(frames) is int and frames in (360, 480),
        "unsupported authored block geometry",
    )
    require(
        re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid word fixture nonce"
    )
    signal = []
    for block in range(DATA_BLOCKS):
        challenge = hashlib.sha256(
            bytes.fromhex(nonce) + block.to_bytes(4, "little")
        ).digest()
        # Nonce-specific low-rate envelopes preserve a measurable quiet analog
        # signal while making each complete digital window challenge-specific.
        left_gain, right_gain = 448 + challenge[0] // 2, 320 + challenge[1] // 2
        for i in range(frames):
            index = block * frames + i
            left = round(left_gain * math.sin(2 * math.pi * 997 * index / 48000))
            right = round(right_gain * math.sin(2 * math.pi * 1601 * index / 48000))
            signal.append((left, right))
    # Nonzero first authored frame separates source onset from zero-filled
    # hardware/reservoir startup without fitting or losing the first data word.
    signal[0] = (257, -263)
    require(
        max(abs(v) for frame in signal for v in frame) <= PEAK_LIMIT,
        "unsafe fixture peak",
    )
    signal.extend([(0, 0)] * (TAIL_BLOCKS * frames))
    return signal


def generate(output, nonce, frames=FRAMES):
    require(
        type(frames) is int and frames in (360, 480),
        "unsupported authored block geometry",
    )
    repository = Path(__file__).resolve().parents[1]
    require(
        output.is_absolute() and not output.resolve().is_relative_to(repository),
        "word fixture output must be absolute and external",
    )
    require(
        re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid fixture job nonce"
    )
    output.mkdir()
    header = [
        "/* Authored low-level PCM; independent expectations retained externally. */",
        f'#define WORD_JOB_NONCE "{nonce}"',
        f"#define WORD_DATA_BLOCKS {DATA_BLOCKS}U",
        f"#define WORD_TAIL_BLOCKS {TAIL_BLOCKS}U",
        f"#define WORD_INPUT_FRAMES {frames}U",
        f"#define WORD_PEAK_LIMIT {PEAK_LIMIT}U",
    ]
    rows = []
    for epoch in range(2):
        challenge = sha256(bytes.fromhex(nonce) + bytes([epoch]))[:32]
        signal = stimulus(challenge, frames)
        blocks = [
            {"frames": frames, "ppm": 0, "volume": 255, "muted": False}
            for _ in range(DATA_BLOCKS + TAIL_BLOCKS)
        ]
        expected, extents = predict(signal, blocks, 48000, 47619)
        raw = b"".join(struct.pack("<hh", *frame) for frame in signal)
        pcm = b"".join(struct.pack("<hh", *frame) for frame in expected)
        # Real sink's declared startup reservoir: fourteen fixed-rate silence
        # blocks, followed by independently rendered data. No DUT words used.
        startup_frames = (14 * frames * 47619) // 48000
        wire_pcm = bytes(startup_frames * 4) + pcm
        (output / f"epoch-{epoch}.input.pcm").write_bytes(raw)
        (output / f"epoch-{epoch}.expected.pcm").write_bytes(pcm)
        (output / f"epoch-{epoch}.wire_expected.pcm").write_bytes(wire_pcm)
        header.append(f'#define WORD_NONCE_{epoch} "{challenge}"')
        header.append(
            f"static const int16_t word_input_{epoch}[WORD_DATA_BLOCKS][WORD_INPUT_FRAMES * 2U] = {{"
        )
        for i in range(DATA_BLOCKS):
            values = signal[i * frames : (i + 1) * frames]
            header.append(
                "{" + ",".join(str(v) for frame in values for v in frame) + "},"
            )
        header.append("};")
        rows.append(
            {
                "epoch": epoch,
                "nonce": challenge,
                "input_sha256": sha256(raw),
                "expected_sha256": sha256(pcm),
                "wire_expected_sha256": sha256(wire_pcm),
                "startup_frames": startup_frames,
                "input_frames": len(signal),
                "expected_frames": len(expected),
                "data_blocks": DATA_BLOCKS,
                "tail_blocks": TAIL_BLOCKS,
                "peak": max(abs(v) for frame in signal for v in frame),
                "blocks": extents,
            }
        )
    generated = ("\n".join(header) + "\n").encode()
    (output / "word_vectors.h").write_bytes(generated)
    record = {
        "schema_version": 1,
        "nonce": nonce,
        "input_rate": 48000,
        "output_rate": 47619,
        "input_kind": "authored_pcm",
        "block_frames": frames,
        "volume": "bypassed; direct sink input",
        "ppm": "scripted zero; not controller proof",
        "header_sha256": sha256(generated),
        "generator_sha256": sha256(Path(__file__).read_bytes()),
        "oracle_sha256": sha256(
            (repository / "scripts/audio_word_oracle.py").read_bytes()
        ),
        "epochs": rows,
        "scope": "quiet direct-PCM digital/relative-analog diagnostic, not electrical qualification",
    }
    (output / "fixture.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--frames", type=int, choices=(360, 480), default=480)
    args = parser.parse_args()
    generate(args.output, args.nonce, args.frames)


if __name__ == "__main__":
    main()
