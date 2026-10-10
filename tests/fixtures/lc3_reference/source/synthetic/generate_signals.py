#!/usr/bin/env python3
"""Generate portable 48 kHz signed-16-bit PCM LC3 input fixtures.

SPDX-License-Identifier: MIT
Generated samples and manifests: SPDX-License-Identifier: CC0-1.0

The authoritative path uses only integer arithmetic, a fully specified PRNG,
and a fixed CORDIC. It does not depend on libm, NumPy, floating-point rounding,
timestamps, or a system audio converter. See README.md for exact conventions.
"""

import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct


FS = 48_000
ALIGNED = 43_200
UNALIGNED = 43_217
Q31 = 1 << 31
TURN = 1 << 32
MASK32 = TURN - 1
CORDIC_GAIN_INVERSE_Q31 = 1_304_065_748
ATAN_BINARY_TURNS = (
    0x20000000,
    0x12E4051D,
    0x09FB385B,
    0x051111D4,
    0x028B0D43,
    0x0145D7E1,
    0x00A2F61E,
    0x00517C55,
    0x0028BE53,
    0x00145F2F,
    0x000A2F98,
    0x000517CC,
    0x00028BE6,
    0x000145F3,
    0x0000A2FA,
    0x0000517D,
    0x000028BE,
    0x0000145F,
    0x00000A30,
    0x00000518,
    0x0000028C,
    0x00000146,
    0x000000A3,
    0x00000051,
    0x00000029,
    0x00000014,
    0x0000000A,
    0x00000005,
    0x00000003,
    0x00000001,
    0x00000001,
)


def nearest(numerator, denominator):
    """Nearest integer; exact half ties go away from zero."""
    assert denominator > 0
    if numerator < 0:
        return -nearest(-numerator, denominator)
    quotient, remainder = divmod(numerator, denominator)
    return quotient + (2 * remainder >= denominator)


@lru_cache(maxsize=131_072)
def sine_q31(phase):
    """Fixed CORDIC sine: one complete turn is 2**32 phase units."""
    phase &= MASK32
    quadrant, residue = divmod(phase, 1 << 30)
    angle = residue if quadrant in (0, 2) else (1 << 30) - residue
    sign = 1 if quadrant < 2 else -1
    if angle == 0:
        return 0
    if angle == 1 << 30:
        return sign * Q31
    x, y, z = CORDIC_GAIN_INVERSE_Q31, 0, angle
    for shift, angle_step in enumerate(ATAN_BINARY_TURNS):
        if z >= 0:
            x, y, z = x - (y >> shift), y + (x >> shift), z - angle_step
        else:
            x, y, z = x + (y >> shift), y - (x >> shift), z + angle_step
    # The clamp applies only to the approximated unit sine, never to PCM.
    return sign * min(Q31, max(-Q31, y))


def phase_from_ratio(numerator, denominator):
    return nearest((numerator % denominator) * TURN, denominator) & MASK32


def tone_sample(n, frequency_hz, amplitude, phase_offset=0):
    phase = (phase_from_ratio(frequency_hz * n, FS) + phase_offset) & MASK32
    return nearest(amplitude * sine_q31(phase), Q31)


def tone(length, frequency_hz, amplitude, phase_offset=0):
    return [
        tone_sample(n, frequency_hz, amplitude, phase_offset) for n in range(length)
    ]


def raised_cosine(length):
    """A 0..1 Q31 ramp, with exact zero/one endpoints."""
    assert length >= 2
    return [
        nearest(
            Q31
            - sine_q31((phase_from_ratio(n, 2 * (length - 1)) + (1 << 30)) & MASK32),
            2,
        )
        for n in range(length)
    ]


def fade_window(length, fade_samples):
    assert 2 * fade_samples <= length
    ramp = raised_cosine(fade_samples)
    return ramp + [Q31] * (length - 2 * fade_samples) + list(reversed(ramp))


def xorshift32(state):
    assert 0 < state <= MASK32
    state ^= (state << 13) & MASK32
    state ^= state >> 17
    state ^= (state << 5) & MASK32
    return state & MASK32


def seeded_fir_noise(length, seed, amplitude):
    state = seed
    history = [0] * 5
    coefficients = (1, 4, 6, 4, 1)
    output = []
    for _ in range(length):
        state = xorshift32(state)
        value = (state >> 16) - 32768
        history = [value] + history[:-1]
        filtered_numerator = sum(c * s for c, s in zip(coefficients, history))
        output.append(nearest(amplitude * filtered_numerator, 32768 * 16))
    return output


def random_phase_bank(length, seed, component_count=64, amplitude_per_tone=96):
    """Periodic multisine noise; nominal components at 100..6400 Hz."""
    state = seed
    phases = []
    for _ in range(component_count):
        state = xorshift32(state)
        phases.append(state)
    period = []
    for n in range(480):
        period.append(
            sum(
                tone_sample(n, 100 * (i + 1), amplitude_per_tone, phase)
                for i, phase in enumerate(phases)
            )
        )
    return [period[n % len(period)] for n in range(length)], phases


def chirp(length, start_hz, end_hz, amplitude, fade_samples):
    # phi(n) / (2*pi) = f0*n/fs + (f1-f0)*n*n/(2*fs*(L-1)).
    denominator = 2 * FS * (length - 1)
    window = fade_window(length, fade_samples)
    output = []
    for n in range(length):
        numerator = 2 * start_hz * (length - 1) * n + (end_hz - start_hz) * n * n
        unit = sine_q31(phase_from_ratio(numerator, denominator))
        output.append(nearest(amplitude * unit * window[n], Q31 * Q31))
    return output


def fixture_definitions():
    fixtures = []

    def add(name, values, recipe, channels=1, purpose=None):
        fixtures.append(
            {
                "name": name,
                "values": values,
                "channels": channels,
                "recipe": recipe,
                "purpose": purpose or ["reference_decode"],
            }
        )

    for length, label in ((ALIGNED, "aligned"), (UNALIGNED, "unaligned")):
        add(
            "silence_" + label,
            [0] * length,
            {"algorithm": "constant", "value": 0},
            purpose=["reference_decode", "silence_transition"],
        )

    for amplitude in (1, 2, 16):
        add(
            f"tone_1000hz_{amplitude}lsb",
            tone(ALIGNED, 1000, amplitude),
            {
                "algorithm": "tone",
                "frequency_hz": 1000,
                "amplitude_lsb": amplitude,
                "phase_binary_turns": 0,
            },
            purpose=["reference_decode", "low_level"],
        )

    for frequency in (100, 1000, 10_000, 18_000):
        add(
            f"tone_{frequency}hz",
            tone(ALIGNED, frequency, 8192),
            {
                "algorithm": "tone",
                "frequency_hz": frequency,
                "amplitude_lsb": 8192,
                "phase_binary_turns": 0,
            },
            purpose=["reference_decode", "digital_diagnostic"],
        )

    frequencies = (100, 700, 3100, 10_000, 18_000)
    add(
        "multitone",
        [sum(tone_sample(n, f, 2048) for f in frequencies) for n in range(ALIGNED)],
        {
            "algorithm": "sum_of_individually_quantized_tones",
            "frequencies_hz": list(frequencies),
            "amplitude_per_tone_lsb": 2048,
            "phase_binary_turns": 0,
            "peak_bound_lsb": 10240,
        },
    )

    add(
        "noise_fir",
        seeded_fir_noise(ALIGNED, 0x6D2B79F5, 8192),
        {
            "algorithm": "xorshift32_then_fir",
            "seed_u32": 0x6D2B79F5,
            "input_mapping": "(state >> 16) - 32768",
            "fir_numerators": [1, 4, 6, 4, 1],
            "fir_denominator": 16,
            "initial_history": [0, 0, 0, 0, 0],
            "scale_numerator": 8192,
            "scale_denominator": 32768,
            "rounding": "one final rounding after FIR and gain",
            "peak_bound_lsb": 8192,
            "spectral_note": "low-pass FIR; Nyquist zero; not a brick-wall band limit",
        },
    )

    bank, phases = random_phase_bank(ALIGNED, 0x243F6A88)
    add(
        "noise_random_phase_bank",
        bank,
        {
            "algorithm": "periodic_random_phase_multisine",
            "seed_u32": 0x243F6A88,
            "frequencies_hz": list(range(100, 6401, 100)),
            "amplitude_per_tone_lsb": 96,
            "phase_binary_turns": phases,
            "period_samples": 480,
            "peak_bound_lsb": 6144,
            "spectral_note": "100..6400 Hz before quantization; PCM rounding adds small spectral error",
        },
    )

    add(
        "sweep_100_18000hz_unaligned",
        chirp(UNALIGNED, 100, 18_000, 8192, 4800),
        {
            "algorithm": "linear_chirp",
            "nominal_start_hz": 100,
            "nominal_end_hz": 18_000,
            "amplitude_lsb": 8192,
            "phase_binary_turns_at_n0": 0,
            "fade_algorithm": "raised_cosine",
            "fade_samples_each_end": 4800,
            "spectral_note": "nominal sweep below Nyquist; finite envelope is not strictly bandlimited",
        },
    )

    for frame_samples in (480, 360):
        for relative_position, label in (
            (-1, "before"),
            (0, "at"),
            (1, "after"),
            (frame_samples // 2, "middle"),
        ):
            values = [0] * (12 * frame_samples)
            event_index = 6 * frame_samples + relative_position
            values[event_index] = 16_384
            add(
                f"impulse_{frame_samples}samples_{label}",
                values,
                {
                    "algorithm": "single_impulse",
                    "frame_samples": frame_samples,
                    "boundary_index": 6 * frame_samples,
                    "relative_position_samples": relative_position,
                    "event_index": event_index,
                    "amplitude_lsb": 16_384,
                    "spectral_note": "intentional broadband event",
                },
                purpose=["reference_decode", "transient_boundary", "plc_input"],
            )

    burst = [0] * ALIGNED
    burst_start, burst_length, fade_samples = 7201, 960, 96
    window = fade_window(burst_length, fade_samples)
    for n in range(burst_length):
        burst[burst_start + n] = nearest(
            12288 * sine_q31(phase_from_ratio(1000 * n, FS)) * window[n], Q31 * Q31
        )
    add(
        "smooth_tone_burst",
        burst,
        {
            "algorithm": "windowed_tone_burst",
            "start_index": burst_start,
            "burst_samples": burst_length,
            "frequency_hz": 1000,
            "amplitude_lsb": 12288,
            "phase_binary_turns_at_burst_start": 0,
            "fade_algorithm": "raised_cosine",
            "fade_samples_each_end": fade_samples,
        },
        purpose=["reference_decode", "silence_transition", "plc_input"],
    )

    sections = [
        (0, 7200, 0),
        (7200, 14_400, 8192),
        (14_400, 21_600, 16_384),
        (21_600, 28_800, 4096),
        (28_800, 36_000, 0),
        (36_000, UNALIGNED, 8192),
    ]
    gates = []
    for start, stop, amplitude in sections:
        gates.extend(
            tone_sample(n, 1000, amplitude, 1 << 30) for n in range(start, stop)
        )
    add(
        "tone_gates_and_steps_unaligned",
        gates,
        {
            "algorithm": "piecewise_tone_amplitude",
            "frequency_hz": 1000,
            "phase_binary_turns_at_n0": 1 << 30,
            "sections_start_inclusive_stop_exclusive_amplitude_lsb": sections,
            "spectral_note": "rectangular starts/stops/steps intentionally introduce broadband energy",
        },
        purpose=["reference_decode", "silence_transition", "plc_input"],
    )

    ramp = [
        nearest(
            16384 * min(n, ALIGNED - 1 - n) * sine_q31(phase_from_ratio(1000 * n, FS)),
            (ALIGNED // 2 - 1) * Q31,
        )
        for n in range(ALIGNED)
    ]
    add(
        "tone_triangular_envelope",
        ramp,
        {
            "algorithm": "tone_with_triangular_envelope",
            "frequency_hz": 1000,
            "amplitude_lsb": 16_384,
            "phase_binary_turns": 0,
            "envelope_numerator": "min(n, L-1-n)",
            "envelope_denominator": ALIGNED // 2 - 1,
        },
        purpose=["reference_decode", "changing_envelope", "plc_input"],
    )

    left_markers = (7199, 7200, 7201)
    right_markers = (14_399, 14_400, 14_401)
    stereo = []
    for n in range(UNALIGNED):
        left = tone_sample(n, 1000, 8192) + (8192 if n in left_markers else 0)
        right = tone_sample(n, 3100, 6144) + (8192 if n in right_markers else 0)
        stereo.append((left, right))
    add(
        "stereo_channel_id_unaligned",
        stereo,
        {
            "algorithm": "independent_tones_plus_sparse_markers",
            "left_frequency_hz": 1000,
            "right_frequency_hz": 3100,
            "left_amplitude_lsb": 8192,
            "right_amplitude_lsb": 6144,
            "phase_binary_turns": 0,
            "left_marker_indices": left_markers,
            "right_marker_indices": right_markers,
            "marker_amplitude_lsb": 8192,
            "peak_bound_lsb": 16_384,
        },
        channels=2,
        purpose=[
            "reference_decode",
            "channel_routing",
            "stereo_assembly",
            "digital_diagnostic",
        ],
    )

    # The reference executable accepts mono, so preserve exactly the same
    # component samples as explicit inputs; do not resample or re-quantize.
    for channel, label in ((0, "left"), (1, "right")):
        add(
            f"stereo_channel_id_{label}_mono",
            [row[channel] for row in stereo],
            {
                "algorithm": "exact_channel_extraction",
                "source_fixture": "stereo_channel_id_unaligned",
                "source_channel_zero_based": channel,
            },
            purpose=["reference_encode_mono", "channel_routing", "stereo_assembly"],
        )

    return fixtures


def write_fixture(folder, fixture):
    channels = fixture["channels"]
    values = fixture["values"]
    flattened = (
        values if channels == 1 else [sample for row in values for sample in row]
    )
    minimum, maximum = min(flattened), max(flattened)
    if not (-32768 <= minimum <= maximum <= 32767):
        raise ValueError(f"PCM clipping in {fixture['name']}: {minimum}..{maximum}")
    pcm = b"".join(struct.pack("<h", sample) for sample in flattened)
    header = (
        b"RIFF"
        + struct.pack("<I", 36 + len(pcm))
        + b"WAVEfmt "
        + struct.pack(
            "<IHHIIHH", 16, 1, channels, FS, FS * channels * 2, channels * 2, 16
        )
        + b"data"
        + struct.pack("<I", len(pcm))
    )
    blob = header + pcm
    filename = fixture["name"] + ".wav"
    (folder / filename).write_bytes(blob)
    per_channel = (
        [values]
        if channels == 1
        else [[row[c] for row in values] for c in range(channels)]
    )
    return {
        "name": fixture["name"],
        "file": "wav/" + filename,
        "license_spdx": "CC0-1.0",
        "sample_rate_hz": FS,
        "bits_per_sample": 16,
        "encoding": "WAVE_FORMAT_PCM_signed_s16le",
        "channels": channels,
        "samples_per_channel": len(values),
        "duration_seconds_exact": {"numerator": len(values), "denominator": FS},
        "sample_range_each_channel": [
            {"minimum": min(channel), "maximum": max(channel)}
            for channel in per_channel
        ],
        "file_size_bytes": len(blob),
        "sha256_file": hashlib.sha256(blob).hexdigest(),
        "sha256_interleaved_pcm": hashlib.sha256(pcm).hexdigest(),
        "frame_lengths": [
            {
                "samples_per_frame": n,
                "complete_frames": len(values) // n,
                "tail_samples": len(values) % n,
                "extra_samples_to_pad": (-len(values)) % n,
            }
            for n in (480, 360)
        ],
        "purpose": fixture["purpose"],
        "recipe": fixture["recipe"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="new output root for manifest.json and wav/; existing destinations are rejected",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists; frozen fixtures cannot be overwritten")
    if not args.output.parent.is_dir():
        parser.error("output parent must exist")
    folder = args.output / "wav"
    folder.mkdir(parents=True, exist_ok=True)
    records = [write_fixture(folder, fixture) for fixture in fixture_definitions()]
    manifest = {
        "schema_version": 1,
        "license_spdx": "CC0-1.0",
        "source": "synthetically generated; no third-party recordings",
        "generator": "generate_signals.py",
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "integer_arithmetic": "unbounded integers; >> is arithmetic signed right shift",
        "rounding": "nearest integer, exact halfway ties away from zero",
        "phase_units_per_turn": TURN,
        "sine_units_at_positive_one": Q31,
        "cordic_gain_inverse_q31": CORDIC_GAIN_INVERSE_Q31,
        "cordic_atan_binary_turns": list(ATAN_BINARY_TURNS),
        "random_algorithm": "xorshift32: x^=(x<<13)&0xffffffff; x^=x>>17; x^=(x<<5)&0xffffffff; x&=0xffffffff",
        "padding_policy": "input WAVs are never automatically padded; see frame_lengths for tails",
        "fixtures": records,
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"Generated {len(records)} WAVs; {sum(record['file_size_bytes'] for record in records)} WAV bytes."
    )
    print(f"Manifest: {args.output / 'manifest.json'}")


if __name__ == "__main__":
    main()
