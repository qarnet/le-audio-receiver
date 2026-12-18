#!/usr/bin/env python3
"""PB-044: reconstruct the spectrum from frozen 48 kHz LC3 frames.

Diagnostic only. Reads LC3 v1.0 section 3.7 tables from an external text
extract. Reconstructs all cases and compares traces for numerical failures.
No DUT data enters reconstruction. No expected samples are written.
SPDX-License-Identifier: MIT
"""

import argparse
from bisect import bisect_right
from itertools import accumulate
import json
import math
from pathlib import Path
import re
import wave

import numpy as np

from lc3_decode_run import run
from lc3_reference import (
    PROFILES,
    json_file,
    member,
    require,
    sha256,
    validate_reference,
    validate_sources,
)
from lc3_synthesis_check import GEOMETRY, independent_sns, parse, s16, synthesize


SPEC_SHA256 = "98ee752fb6fc7addfe615114e26de4842519d7b3a235a2b0f5cb83c7bb797d44"


def tables(path):
    raw = path.read_bytes()
    require(sha256(raw) == SPEC_SHA256, "unverified LC3 v1.0 table extract")
    text = re.sub(
        r"Bluetooth SIG Proprietary\s+Page \d+ of 221.*?Low Complexity Communication Codec / Specification",
        "",
        raw.decode(),
        flags=re.S,
    )
    text = re.sub(r"\s", "", text)

    def array(name, dtype, *shape):
        key = name + "".join(f"[{n}]" for n in shape) + "={"
        # HFCB ends in a bare closing brace in the v1.0 PDF.
        end = ";" if name.startswith("ac_") else "}"
        body = text.split(key, 1)[1].split(end, 1)[0]
        fields = body.replace("{", "").replace("}", "").split(",")
        return np.array([dtype(x) for x in fields]).reshape(shape)

    def models(name, rows, columns):
        freqs = array(name, int, rows, columns)
        require(np.all(freqs.sum(axis=1) == 1024), "invalid arithmetic model")
        return [list(accumulate(row.tolist(), initial=0)) for row in freqs]

    return {
        "order": models("ac_tns_order_freq", 2, 8)[0],  # Both profiles at 96 kb/s
        "coef": models("ac_tns_coef_freq", 8, 17),
        "spec": models("ac_spec_freq", 64, 17),
        "lookup": array("ac_spec_lookup", lambda x: int(x, 16), 4096),
        "lf": array("LFCB", float, 32, 8),
        "hf": array("HFCB", float, 32, 8),
        "gains": [
            array(f"sns_vq_{name}_adj_gains", float, size) / 4096
            for name, size in (("reg", 2), ("reg_lf", 4), ("near", 4), ("far", 8))
        ],
        480: (array("I_48000", int, 65), array("w_N480", float, 960)),
        360: (array("I_48000_7.5ms", int, 65), array("w_N360", float, 720)),
    }


class Frame:
    """LC3 3.4.2: backward raw fields and forward range-coded symbols."""

    def __init__(self, data):
        self.data = data
        self.raw = int.from_bytes(data, "big")
        self.available = 8 * len(data)
        self.position = 3
        self.width = 0xFFFFFF
        self.value = int.from_bytes(data[:3], "big")

    def read(self, n):
        self.available -= n
        require(self.available >= 0, "side data exhausted")
        result = self.raw % (1 << n)
        self.raw >>= n
        return result

    def symbol(self, model):
        unit = self.width // 1024
        symbol = bisect_right(model, self.value // unit) - 1
        require(0 <= symbol < len(model) - 1, "invalid arithmetic code")
        self.value -= unit * model[symbol]
        self.width = unit * (model[symbol + 1] - model[symbol])
        while self.width < 65536:
            require(self.position < len(self.data), "range data exhausted")
            self.value = self.value * 256 + self.data[self.position]
            self.position += 1
            self.width *= 256
        return symbol

    def residual_count(self):
        used = (self.position - 3) * 8 + 26 - self.width.bit_length()
        require(used <= self.available, "side and arithmetic fields overlap")
        return self.available - used


def sns_fields(bits):
    """Unpack the two SNS index families (section 3.4.7.2)."""
    low, high, family = bits.read(5), bits.read(5), bits.read(1)
    gain, sign = bits.read(1 + family), bits.read(1)
    joint = bits.read(25 - family)
    if not family:
        extension, index = divmod(joint, 2390004)
        require(extension < 14, "invalid SNS joint index")
        if extension >= 2:
            return low, high, 0, gain, index, sign, *divmod(extension - 2, 2)
        return low, high, 1, 2 * gain + extension, index, sign, 0, 0
    if joint < 15158272:
        return low, high, 2, gain, joint, sign, 0, 0
    index, extra = divmod(joint - 15158272, 2)
    require(index < 774912, "invalid SNS far index")
    return low, high, 3, 2 * gain + extra, index, sign, 0, 0


def spectrum(data, table):
    """Recover spectral values up to global gain (sections 3.4.2 to 3.4.5)."""
    require(len(data) in (90, 120), "unsupported frozen profile")
    size = 4 * len(data)
    encoded = GEOMETRY[size][1]
    bits = Frame(data)
    bw, end = bits.read(3), 2 * (1 + bits.read(8))
    require(
        bw <= 4 and end <= encoded and not bits.read(1),
        "invalid bandwidth, extent or unsupported LSB mode",
    )
    gain = bits.read(8)
    enabled = [bits.read(1) for _ in range(1 + (bw >= 3))]
    pitch = bits.read(1)
    side = sns_fields(bits)
    if pitch:
        require(not bits.read(1), "active LTPF not modeled")
        bits.read(9)
    noise = bits.read(3)
    filters = []
    for active in enabled:
        order = 1 + bits.symbol(table["order"]) if active else 0
        filters.append([bits.symbol(table["coef"][i]) - 8 for i in range(order)])

    # Pair contexts depend on the previously decoded two symbols, band and rate.
    x = np.zeros(encoded)
    context = 0
    for i in range(0, end, 2):
        base = context + 512 * (len(data) > 100) + 256 * (i > encoded // 2)
        for level in range(14):
            model = table["lookup"][base + 1024 * min(level, 3)]
            code = bits.symbol(table["spec"][model])
            if code != 16:
                break
            pair = bits.read(2)
            x[i] += (pair & 1) << level
            x[i + 1] += (pair >> 1) << level
        else:
            raise ValueError("spectral escape overflow")
        for j, high in enumerate((code % 4, code // 4)):
            x[i + j] += high << level
            if x[i + j] and bits.read(1):
                x[i + j] *= -1
        state = (
            1 + (level + 1) * (code % 4 + code // 4)
            if level < 2
            else 12 + min(level, 3)
        )
        context = 16 * (context % 16) + state

    # Seed is defined on the signed integer spectrum, before residual refinement.
    seed = int(np.abs(x) @ np.arange(encoded))
    occupied = np.flatnonzero(x)
    silent = not len(occupied) and end == 2 and gain == 0 and noise == 7
    for k in occupied[: bits.residual_count()]:
        x[k] += math.copysign(1 / 16, x[k]) + (2 * bits.read(1) - 1) / 4
    stop = encoded * (bw + 1) // 5
    if not silent:
        radius = 3 if size == 480 else 2
        counts = np.convolve(x[:stop] != 0, np.ones(2 * radius + 1), "same")
        for k in np.flatnonzero(counts == 0):
            if k >= size // 20:
                seed = (13849 + seed * 31821) % 65536
                x[k] = (8 - noise) / (16 if seed < 32768 else -16)
    # Equations 120 and 121, sample-rate index 4, below the 115-step cap.
    x *= 10 ** ((gain - 130 - 8 * len(data) // 50) / 28)
    return x, filters, stop, side


def tns(x, filters, stop, q15):
    """3.4.6 lattice, once with mathematical sine and once with Q15 coefficients."""
    state = np.zeros(8)
    y = x.copy()
    begin = len(x) * 3 // 100
    for i, indices in enumerate(filters):
        end = stop * (i + 1) // len(filters)
        if indices:
            rc = np.sin(np.array(indices) * (math.pi / 17))
            if q15:
                rc = np.rint(rc * 32768) / 32768
            for k in range(begin, end):
                terms = rc * state[: len(rc)]
                partial = y[k] - np.cumsum(terms[::-1])[::-1]
                state[1 : len(rc)] = state[: len(rc) - 1] + partial[:-1] * rc[:-1]
                state[0] = y[k] = partial[0]
        begin = end
    return y


def score(samples, expected):
    """Cross-check lc3_decode_compare using normalized binary64 samples."""
    require(samples.shape == expected.shape and samples.size, "sample extent mismatch")
    delta = (samples.astype(np.float64) - expected) / 32768
    rms = math.sqrt(np.mean(delta**2))
    mad = np.max(np.abs(delta))
    return {
        "rms_s16": float(rms * 32768),
        "peak_s16": float(mad * 32768),
        "passed": bool(
            rms <= 2**-13 / math.sqrt(12)
            and mad <= 0.00148
            and (np.any(expected) or not np.any(samples))
        ),
    }


def check(case, args, table, recorded):
    root = args.root
    size = case["samples_per_frame"]
    delayed, encoded = GEOMETRY[size]
    bands, window = table[size]
    count = case["frame_count"]
    width = case["octets_per_frame"]
    profile, source = case["profile"], case["source_id"]
    key = profile + "--" + source
    data = member(root, case["frames"]["path"]).read_bytes()
    with wave.open(str(member(root, case["pcm_full"]["path"]))) as wav:
        require(wav.getparams()[:4] == (1, 2, 48000, count * size), "wrong WAV format")
        ref_bytes = wav.readframes(count * size)
    reference = np.frombuffer(ref_bytes, dtype="<i2")
    pcm = member(args.decoder, key + ".pcm").read_bytes()
    require(
        recorded["profile"] == profile
        and recorded["source_id"] == source
        and recorded["payload_sha256"] == sha256(data)
        and recorded["actual_pcm_sha256"] == sha256(pcm)
        and recorded["reference_pcm_sha256"] == sha256(ref_bytes)
        and len(pcm) == count * size * 4,
        f"decoder report/input mismatch: {key}",
    )
    actual, right = np.frombuffer(pcm, dtype="<i2").reshape(-1, 2).T
    require(np.array_equal(actual, right), "different mono channels")
    native = score(actual, reference)
    require(
        native["passed"] is recorded["passed"]
        and native["peak_s16"] == recorded["max_abs_error"]
        and native["rms_s16"] == recorded["normalized_rms"] * 32768,
        f"independent PCM score disagrees: {key}",
    )
    report = {
        "profile": profile,
        "source": source,
        "frames": count,
        "active_tns": 0,
        "native_vs_reference": native,
        "traced_coefficients": 0,
    }
    # Check every disagreement at the actual stage boundary. Do not silently
    # substitute another capture or accept an observer that changes output.
    rows = None
    if not native["passed"]:
        evidence = args.output / key
        observed, _ = run(
            args.instrumented,
            data,
            PROFILES[profile]["frame_us"],
            1,
            width,
            count,
            evidence=evidence,
            stage_budget=4_194_304,
        )
        require(observed == pcm, "observer changed production PCM")
        w, rows = parse((evidence / "synthesis.bin").read_bytes(), count, size)
        report.update(
            traced_coefficients=count * encoded,
            max_window_delta=float(max(abs(w - window[: len(w)]))),
            max_codebook_delta=0.0,
        )
    stages = []
    for i in range(count):
        x, filters, stop, side = spectrum(data[i * width : (i + 1) * width], table)
        report["active_tns"] += int(any(filters))
        low, high, shape, index = side[:4]
        cb = np.concatenate((table["lf"][low], table["hf"][high]))
        gain = table["gains"][shape][index]
        if rows is not None:
            sns = rows[i][-1]
            require(
                sns is not None
                and side == sns[0]
                and gain == sns[2]
                and np.array_equal(bands, sns[3]),
                f"SNS side mismatch at {key} frame {i}",
            )
            report["max_codebook_delta"] = max(
                report["max_codebook_delta"], float(max(abs(cb - sns[1])))
            )
        stages.append((x, filters, stop, side, cb, gain))
    for label in ("sine", "q15"):
        history = np.zeros(delayed)
        frames, errors = [], []
        for i, (x, filters, stop, side, cb, gain) in enumerate(stages):
            before = tns(x, filters, stop, label == "q15")
            if rows is not None:
                errors.append(before - rows[i][-1][4])
            shaped = independent_sns((side, cb, gain, bands, before, None))
            frame, history = synthesize(
                np.pad(shaped, (0, size - encoded)), history, window[: size + delayed]
            )
            frames.append(frame)
        samples = s16(np.concatenate(frames))
        report[label] = dict(
            pre_sns_max=float(np.max(np.abs(errors))) if errors else None,
            pre_sns_rms=float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
            vs_native=score(samples, actual),
            vs_reference=score(samples, reference),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("tests/fixtures/lc3_reference"))
    parser.add_argument("--decoder", type=Path, required=True)
    parser.add_argument("--instrumented", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    table = tables(args.spec)
    _, resources = validate_sources(args.root)
    reference = validate_reference(args.root, resources)
    decoder = json_file(args.decoder / "result.json")
    require(
        decoder["status"] == "complete"
        and decoder["execution"] == "decoder"
        and decoder["full_matrix"] is True
        and decoder["reference_index_sha256"]
        == sha256((args.root / "reference-index.json").read_bytes())
        and len(reference["cases"]) == len(decoder["cases"]),
        "need the full production decoder comparison",
    )
    require(
        not args.output.resolve().is_relative_to(args.root.resolve()),
        "output inside corpus",
    )
    args.output.mkdir()
    results = []
    for case, recorded in zip(reference["cases"], decoder["cases"]):
        row = check(case, args, table, recorded)
        results.append(row)
        print(
            row["profile"], row["source"],
            "RMS vs reference (S16):",
            *(row[label]["vs_reference"]["rms_s16"] for label in ("sine", "q15")),
            flush=True,
        )
    report = {
        "scope": "spectral diagnosis only, no conformance or acceptance verdict",
        "decoder_sha256": decoder["executable_sha256"],
        "decoder_report_sha256": sha256((args.decoder / "result.json").read_bytes()),
        "instrumented_sha256": sha256(args.instrumented.read_bytes()),
        "spec_extract_sha256": SPEC_SHA256,
        "cases": results,
    }
    with (args.output / "result.json").open("x") as out:
        json.dump(report, out, indent=2, allow_nan=False)
