#!/usr/bin/env python3
"""Relative stereo measurements for quiet authored capture, no quality acceptance.

Original samples stay unchanged. Spectral window selection is a measurement only;
whole-file/10ms records remain, and continuity/fidelity are explicitly ungraded.
SPDX-License-Identifier: MIT
"""

import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np

from lc3_reference import pcm_wav, require, sha256


def db_ratio(value, reference):
    return 10 * math.log10(value / reference) if value > 0 and reference > 0 else None


def measure(data, expected_hz=(997, 1601), span_hz=50):
    parsed = pcm_wav(data)
    require(
        parsed["channels"] == 2 and 48000 <= parsed["samples"] <= 130 * 48000,
        "relative analysis requires bounded stereo capture of at least one second",
    )
    require(
        type(span_hz) is int and 1 <= span_hz <= 100,
        "invalid spectral measurement search span",
    )
    require(
        len(expected_hz) == 2
        and all(100 < frequency < 23000 for frequency in expected_hz),
        "invalid expected carrier frequencies",
    )
    samples = np.frombuffer(parsed["pcm"], dtype="<i2").reshape((-1, 2))
    trajectory = []
    for start in range(0, len(samples), 480):
        block = samples[start : start + 480].astype(np.float64)
        trajectory.append(
            {
                "first_frame": start,
                "frames": len(block),
                "rms": np.sqrt(np.mean(block * block, axis=0)).tolist(),
                "dc": np.mean(block, axis=0).tolist(),
            }
        )
    # One shared contiguous spectral window, not per-channel best alignment or
    # per-window source synchronization. This does not score missing intervals.
    energy = np.sum(samples.astype(np.float64) ** 2, axis=1)
    cumulative = np.concatenate(([0.0], np.cumsum(energy)))
    candidates = np.arange(0, len(samples) - 48000 + 1, 480)
    start = int(
        candidates[np.argmax(cumulative[candidates + 48000] - cumulative[candidates])]
    )
    window = np.hanning(48000)
    frequency = np.fft.rfftfreq(48000, 1 / 48000)
    normalization = 48000 * float(np.dot(window, window))
    spectra = []
    for channel in (0, 1):
        active = samples[start : start + 48000, channel].astype(np.float64)
        transform = np.fft.rfft((active - np.mean(active)) * window)
        power = np.abs(transform) ** 2 / normalization
        power[1:-1] *= 2
        spectra.append(power)
    # Locate each carrier once from joint energy. Wrong-channel measurements
    # then use that same frequency, rather than searching their noise floor.
    joint = spectra[0] + spectra[1]
    located = []
    for nominal in expected_hz:
        indices = np.flatnonzero(
            (frequency >= nominal - span_hz) & (frequency <= nominal + span_hz)
        )
        peak = int(indices[np.argmax(joint[indices])])
        estimate = None
        if joint[peak] > 0:
            shift = 0.0
            if 0 < peak < len(joint) - 1 and np.all(joint[peak - 1 : peak + 2] > 0):
                left, center, right = np.log(joint[peak - 1 : peak + 2])
                denominator = left - 2 * center + right
                if denominator:
                    shift = float(
                        np.clip(0.5 * (left - right) / denominator, -0.5, 0.5)
                    )
            estimate = float(frequency[peak] + shift)
        located.append(
            (nominal, peak, estimate, bool(peak in (indices[0], indices[-1])))
        )
    channels = []
    for channel in (0, 1):
        all_values = samples[:, channel].astype(np.float64)
        noise = all_values[:2400]
        noise_variance = float(np.mean((noise - np.mean(noise)) ** 2))
        power = spectra[channel]
        carriers = []
        for nominal, peak, estimate, clipped in located:
            band_center = float(frequency[peak]) if estimate is None else estimate
            # Two-bin halfwidth covers the one-second Hann main lobe while
            # retaining separation from the independently observed USB 1kHz line.
            band = float(np.sum(power[np.abs(frequency - band_center) <= 2]))
            carriers.append(
                {
                    "expected_hz": nominal,
                    "estimated_hz_under_nominal_adc_clock": estimate,
                    "band_power_counts_squared": band,
                    "search_edge_peak": clipped,
                    "band_to_initial_noise_variance_db": db_ratio(band, noise_variance),
                }
            )
        own, other = carriers[channel], carriers[1 - channel]
        channels.append(
            {
                "channel": channel,
                "whole_rms_counts": float(np.sqrt(np.mean(all_values**2))),
                "whole_dc_counts": float(np.mean(all_values)),
                "min_counts": int(np.min(all_values)),
                "max_counts": int(np.max(all_values)),
                "rail_samples": int(
                    np.count_nonzero(
                        (samples[:, channel] == -32768) | (samples[:, channel] == 32767)
                    )
                ),
                "initial_50ms_dc_removed_rms_counts": math.sqrt(noise_variance),
                "carriers": carriers,
                "declared_carrier_dominates_opposite": own["band_power_counts_squared"]
                > other["band_power_counts_squared"],
            }
        )
    return {
        "schema_version": 1,
        "wav_sha256": sha256(data),
        "frames": len(samples),
        "declared_adc_rate": 48000,
        "spectral_window_first_frame": start,
        "spectral_window_frames": 48000,
        "spectral_bin_width_hz": 1,
        "spectral_search_span_hz": span_hz,
        "carrier_band_halfwidth_hz": 2,
        "carrier_frequency_locator": "joint channel energy; no channel permutation",
        "numpy_version": np.__version__,
        "channels": channels,
        "trajectory_10ms": trajectory,
        "qualified": False,
        "continuity_evaluated": False,
        "scope": "relative levels/spectrum/channel measurements, not calibrated frequency/headroom/fidelity or presentation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(
        args.wav.stat().st_size <= 26_000_000, "capture file outside measurement budget"
    )
    report = measure(args.wav.read_bytes())
    with args.output.open("x") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    sys.exit(main())
