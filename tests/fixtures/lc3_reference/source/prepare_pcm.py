#!/usr/bin/env python3
"""Deterministically trim native 48 kHz PCM WAV and split channels.

SPDX-License-Identifier: MIT
No resampling, mixing, normalization, dithering, or timestamps.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path


def round_ratio(n, d):
    """Nearest integer, exact ties away from zero."""
    sign = -1 if n < 0 else 1
    q, r = divmod(abs(n), d)
    return sign * (q + (2 * r >= d))


def canonical_wav(samples, channels):
    pcm = b"".join(struct.pack("<h", x) for x in samples)
    align = channels * 2
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm),
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        48000,
        48000 * align,
        align,
        16,
        b"data",
        len(pcm),
    )
    return header + pcm, pcm


def read_wav(blob):
    if len(blob) < 12 or blob[:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise ValueError("Require RIFF WAVE")
    end = 8 + struct.unpack_from("<I", blob, 4)[0]
    if end > len(blob):
        raise ValueError("Truncated RIFF")
    fmt = data = None
    offset = 12
    while offset + 8 <= end:
        tag, size = struct.unpack_from("<4sI", blob, offset)
        first = offset + 8
        if first + size > end:
            raise ValueError("Truncated RIFF chunk")
        if tag == b"fmt ":
            fmt = blob[first : first + size]
        elif tag == b"data":
            if data is not None:
                raise ValueError("Multiple data chunks are unsupported")
            data = blob[first : first + size]
        offset = first + size + (size & 1)
    if fmt is None or len(fmt) < 16 or data is None:
        raise ValueError("Missing fmt or data chunk")
    kind, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", fmt)
    if kind not in (1, 3) or channels < 1 or rate != 48000:
        raise ValueError("Require native 48 kHz PCM integer or IEEE float WAVE")
    if (kind == 1 and bits not in (16, 24, 32)) or (kind == 3 and bits != 32):
        raise ValueError("Require signed PCM16/24/32 or float32")
    width = bits // 8
    if align != width * channels or byte_rate != rate * align or len(data) % align:
        raise ValueError("Invalid PCM sizes")
    return kind, channels, width, rate, len(data) // align, data


def float32_to_s16(raw, gain_n, gain_d):
    """IEEE 754 value to S16 through an exact integer rational; no float ops."""
    word = int.from_bytes(raw, "little")
    exponent = (word >> 23) & 255
    mantissa = word & 0x7FFFFF
    if exponent == 255:
        raise ValueError("Nonfinite input sample")
    power = -149 if exponent == 0 else exponent - 150
    significand = mantissa if exponent == 0 else mantissa | (1 << 23)
    number = significand * gain_n * 32768
    if word >> 31:
        number = -number
    if power >= 0:
        return round_ratio(number << power, gain_d)
    return round_ratio(number, gain_d << -power)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--start", type=int, default=0, help="Sample-frame offset, inclusive"
    )
    p.add_argument("--count", type=int, help="Number of sample frames; default to end")
    p.add_argument(
        "--gain",
        default="1/2",
        help="Exact nonnegative rational gain <= 1; default 1/2",
    )
    p.add_argument(
        "--lead-silence",
        type=int,
        default=0,
        help="Prepend this many zero sample frames",
    )
    p.add_argument(
        "--tail-silence",
        type=int,
        default=0,
        help="Append this many zero sample frames",
    )
    args = p.parse_args()
    if args.output.exists():
        p.error("output already exists; frozen fixtures cannot be overwritten")
    if not args.output.parent.is_dir():
        p.error("output parent must exist")
    numerator, denominator = map(int, args.gain.split("/"))
    if not (
        0 <= numerator <= denominator
        and denominator > 0
        and args.start >= 0
        and args.lead_silence >= 0
        and args.tail_silence >= 0
    ):
        p.error("Require 0 <= gain <= 1, positive denominator, nonnegative start")
    source_bytes = args.source.read_bytes()
    try:
        kind, channels, width, rate, total, full_data = read_wav(source_bytes)
    except ValueError as exc:
        p.error(str(exc))
    count = total - args.start if args.count is None else args.count
    if count <= 0 or args.start + count > total:
        p.error("Trim must be a nonempty range wholly inside the source")
    data = full_data[
        args.start * channels * width : (args.start + count) * channels * width
    ]
    integer_denominator = denominator * (1 << (8 * width - 16))
    separated = [[] for _ in range(channels)]
    for frame in range(count):
        for channel in range(channels):
            offset = (frame * channels + channel) * width
            raw = data[offset : offset + width]
            if kind == 1:
                value = round_ratio(
                    int.from_bytes(raw, "little", signed=True) * numerator,
                    integer_denominator,
                )
            else:
                try:
                    value = float32_to_s16(raw, numerator, denominator)
                except ValueError as exc:
                    p.error(str(exc))
            if not -32768 <= value <= 32767:
                p.error("Quantization exceeds S16: reduce gain (no silent saturation)")
            separated[channel].append(value)
    for samples in separated:
        samples[:0] = [0] * args.lead_silence
        samples.extend([0] * args.tail_silence)
    output_count = count + args.lead_silence + args.tail_silence
    args.output.mkdir(parents=True, exist_ok=True)
    files = []

    def emit(name, samples, nch):
        wav, pcm = canonical_wav(samples, nch)
        (args.output / name).write_bytes(wav)
        files.append(
            {
                "file": name,
                "channels": nch,
                "sample_frames": output_count,
                "sample_rate_hz": 48000,
                "bits_per_sample": 16,
                "peak_abs_pcm": max(map(abs, samples)),
                "file_sha256": hashlib.sha256(wav).hexdigest(),
                "pcm_sha256": hashlib.sha256(pcm).hexdigest(),
            }
        )

    for channel, samples in enumerate(separated):
        emit(f"{args.source.stem}.ch{channel}.wav", samples, 1)
    if channels > 1:
        emit(
            f"{args.source.stem}.interleaved.wav",
            [separated[ch][n] for n in range(output_count) for ch in range(channels)],
            channels,
        )
    metadata = {
        "source_file": args.source.name,
        "source_file_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "source_sample_rate_hz": rate,
        "source_bits_per_sample": width * 8,
        "source_encoding": "signed integer PCM" if kind == 1 else "IEEE float32",
        "source_channels": channels,
        "source_sample_frames": total,
        "start_sample_frame": args.start,
        "selected_sample_frames": count,
        "lead_silence_sample_frames": args.lead_silence,
        "tail_silence_sample_frames": args.tail_silence,
        "output_sample_frames": output_count,
        "gain": args.gain,
        "rounding": "nearest, ties away from zero",
        "dither": "none",
        "resampling": "none",
        "files": files,
    }
    (args.output / "preparation.json").write_text(
        json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {"source": args.source.name, "files": len(files), "sample_frames": count}
        )
    )


if __name__ == "__main__":
    main()
