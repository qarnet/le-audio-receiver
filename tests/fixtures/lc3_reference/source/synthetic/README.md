# Deterministic synthetic LC3 input corpus

This starter supplies 27 original synthetic PCM WAVs, their generation recipes,
and SHA-256 hashes. All WAVs use 48,000 samples/s, integer signed 16-bit
little-endian PCM, and a minimal 44-byte WAV header. The ordinary fixtures are
mono; the channel-ID fixture has two channels plus exact extracted mono files
for the reference encoder. No LC3 executable, encoded bitstream, decoded
reference output, or external recording is included.

Generator code and this documentation are MIT licensed. Generated synthetic
samples and `manifest.json` are dedicated to the public domain under CC0 1.0.
See `LICENSE.code.txt` and `LICENSE.samples.txt`.

## Regenerate

Run with Python 3.8 or later; no third-party dependency is needed:

```sh
python3 generate_signals.py --output /tmp/lc3-second-build
```

Output must be explicit and must not already exist; its parent must exist.
This repository adaptation prevents accidental writes over frozen fixtures.
Compare regenerated WAVs before a reviewed corpus update; ordinary tests never
regenerate reference expectations.

The output consists of `wav/*.wav` and `manifest.json`. There are no timestamps,
locale-dependent numbers, filesystem paths, or Python-version strings in the
outputs. The manifest records the exact generator source hash. Two runs of the
same unchanged generator must produce identical WAV and manifest bytes.
Python's integers, signed arithmetic right shifts, `struct.pack('<h', ...)`,
UTF-8 JSON, and fixed recipes define the portable representation.

## Authoritative arithmetic

The code, rather than a host `sin()` implementation, defines the exact samples.
There is no floating-point or `libm` dependency. For any integer numerator `a`
and positive denominator `b`, `nearest(a,b)` rounds `a/b` to the closest integer;
an exact halfway case rounds away from zero. Negative values are rounded by
negating the positive result. Every named amplitude below is an integer PCM
amplitude in LSB units; one LSB is 1/32768 of the magnitude of negative full scale.

For a frequency `f`, sample index `n`, and phase offset `p`, form the phase

`phase = (nearest(((f*n) mod 48000) * 2^32, 48000) + p) mod 2^32`.

One turn is exactly `2^32` phase units. `sine_q31(phase)` uses the fixed
31-iteration integer CORDIC in `generate_signals.py`, with inverse gain
`1304065748`, the fixed arctangent table copied into the manifest, signed
arithmetic shifts, and quadrant reduction. It returns an approximation to
`2^31 * sin(2*pi*phase/2^32)`. Cardinal phases are explicitly exact; the result
is clamped to `[-2^31, 2^31]` to bound the unit sine approximation. A basic tone
is `nearest(A * sine_q31(phase), 2^31)`. That clamp is not PCM clipping: all final
PCM samples are range checked and generation fails if clipping would occur.

Phase quantization and final PCM quantization create small spectral error.
These fixtures are deterministic numeric inputs, not ideal infinitely precise
mathematical sinusoids. A 1-LSB tone has only values -1, 0, and +1, so its
quantized waveform has substantial relative harmonic content by design.

All fixtures start at phase zero unless their manifest explicitly gives another
phase. Gated/step tones start at a quarter turn to ensure a real amplitude
discontinuity at the selected step indices. The stereo tones each start at zero.

## Durations and codec boundaries

The common length is 43,200 samples/channel = 0.9 seconds: exactly 90 frames of
480 samples (10 ms) and 120 frames of 360 samples (7.5 ms). The nonaligned length
is 43,217 samples/channel = 43217/48000 seconds: 90 or 120 complete frames plus
17 samples in either configuration. Padding would add 463 samples for a 10 ms
frame or 343 samples for a 7.5 ms frame. The generator does not pad input WAVs.

The impulse fixtures are 5,760 samples (12 x 480, or 16 x 360) or 4,320 samples
(12 x 360, or 9 x 480). At 48 kHz, a convenient 48,000-sample one-second clip
aligns to 10 ms frames but leaves 120 samples after its last complete 7.5 ms
frame. Do not silently treat every whole-second recording as frame aligned.

## Signal definitions

Every file's exact sample count, channel count, minima/maxima, PCM SHA-256,
complete WAV SHA-256, and parameters are in `manifest.json`.

| Fixture family | Exact recipe | Length/channel and purpose |
| --- | --- | --- |
| `silence_*` | `x[n] = 0`. | 43,200 and 43,217; zero-input decode, transitions, input-tail handling. |
| `tone_1000hz_{1,2,16}lsb` | Basic 1,000 Hz tone with `A = 1, 2, 16`. | 43,200; near-quantization-floor behavior and gain/rounding effects. |
| `tone_{100,1000,10000,18000}hz` | Basic tone with `A = 8192`. | 43,200; low/middle/high frequency probes, digital diagnostics. |
| `multitone` | Sum five separately quantized zero-phase tones at 100, 700, 3,100, 10,000, 18,000 Hz; each `A = 2048`. | 43,200; simultaneous bands; conservative peak bound 10,240 LSB. |
| `noise_fir` | Xorshift32 noise, seed `0x6D2B79F5`; mapping `(state >> 16) - 32768`; causal FIR `[1,4,6,4,1]/16`, zero initial history; scale by `8192/32768`; one final rounding. | 43,200; deterministic broadband/low-pass input; peak bound 8,192 LSB. |
| `noise_random_phase_bank` | 64 separately quantized tones at `100*k` Hz for `k = 1..64`, each `A = 96`; successive xorshift32 states from `0x243F6A88` give binary-turn phases. Generate 480 samples and repeat. | 43,200; periodic random-phase noise, nominal 100..6,400 Hz; peak bound 6,144 LSB. |
| `sweep_100_18000hz_unaligned` | Phase in turns `100*n/48000 + 17900*n^2/(2*48000*(L-1))`, converted to binary turns with `nearest`; `A = 8192`; 4,800-sample raised-cosine fade at each end. | 43,217; frequency-dependent decode, envelope, tail handling. |
| `impulse_{480,360}samples_*` | All zero except one sample of +16,384 at `6*N + d`; `N = 480 or 360`; `d = -1, 0, +1, N/2` in four separate files for each `N`. | `12*N`; guards around one broadband event just before/at/after a boundary and mid-frame. |
| `smooth_tone_burst` | 1,000 Hz, `A = 12288`, local phase zero; 960-sample burst starts at sample 7,201; raised-cosine fades of 96 samples at each end. | 43,200; guarded controlled transient and silence recovery. |
| `tone_gates_and_steps_unaligned` | 1,000 Hz, quarter-turn global starting phase; amplitudes 0, 8,192, 16,384, 4,096, 0, 8,192 in intervals `[0,7200)`, `[7200,14400)`, `[14400,21600)`, `[21600,28800)`, `[28800,36000)`, `[36000,43217)`. | 43,217; abrupt starts/stops, gain steps, recovery. |
| `tone_triangular_envelope` | 1,000 Hz, zero phase; amplitude `16384 * min(n,L-1-n)/(L/2-1)`; one final rounding after multiplying the unit sine. | 43,200; continuous changing envelope; two central samples reach envelope amplitude 16,384. |
| `stereo_channel_id_unaligned` | Left: 1,000 Hz, `A = 8192`; right: 3,100 Hz, `A = 6144`. Add +8,192 LSB markers at left indices 7,199/7,200/7,201 and right indices 14,399/14,400/14,401. | 43,217 stereo; channel swap/drop/duplication and assembly checks; peak bound 16,384 LSB. |
| `stereo_channel_id_{left,right}_mono` | Exact extraction of channel 0 or 1 from the stereo fixture; no resampling or additional quantization. | 43,217 mono; compatible inputs for separate reference encoding. |

The raised-cosine fade-in of `F` samples uses

`r[k] = nearest((2^31 - sine_q31(quarter_turn + phase_from_ratio(k, 2*(F-1)))) / 2)`

for `0 <= k < F`, where the displayed division means the integer `nearest`
operation. The middle envelope samples equal `2^31`; fade-out is the exact
reverse of fade-in. The final windowed PCM sample is
`nearest(A * sine_q31(phase) * envelope, 2^62)`.

The xorshift32 recurrence starts from a specified nonzero unsigned 32-bit seed:

```text
x ^= (x << 13) & 0xffffffff
x ^= x >> 17
x ^= (x << 5) & 0xffffffff
x &= 0xffffffff
```

Every state is explicitly masked to 32 bits; no implementation-defined native
integer overflow or language-default PRNG is used. The FIR's transfer function
is `H(z) = (1 + z^-1)^4 / 16`, with magnitude `cos^4(pi*f/48000)` for frequencies
from zero to Nyquist. It suppresses high-frequency content and has an exact
Nyquist zero. It is not a hard band limit. The random-phase bank is confined to
its listed frequencies before phase/sample quantization; the quantized result
has small additional spectral components.

The sweep's nominal instantaneous frequencies stay well below 24 kHz Nyquist.
Its finite envelope, and any finite observation of a tone, is not strictly
bandlimited. The rectangular steps, markers, and single-sample impulses are
deliberately broadband. No generator silently clips them or pretends they are
bandlimited. Conservative amplitude bounds leave ample PCM headroom.

## Use with independent reference results

1. Record the reference executable version and its hash, exact command/options,
   input WAV hash, 48 kHz configuration, frame duration, frame byte budget, and
   any delay/padding handling in a separate generation manifest.
2. Feed each mono source to the reference encoder. Encode the stereo fixture's
   exact left/right mono components separately with the same duration and byte
   budget. Reference-encode outputs must be stored as raw per-frame payloads or
   extracted explicitly from the reference tool's file container.
3. Decode those exact encoded bytes with the reference decoder and preserve its
   output PCM unchanged. Compare receiver decoder output to that reference
   output using an explicitly documented delay, trimming and rounding policy.
   Comparison to the original source PCM measures lossy error, not decode
   correctness. Preserve expected output length and channel order.
4. Exercise both two-stream stereo and two-channel-frames-in-one-SDU assembly
   using the same independently generated left/right frames. Label payload
   channel order and maintain separate codec state for each channel.
5. Create loss schedules separately from audio: initial loss, one lost frame,
   bursts, periodic loss, and left-only/right-only loss. Record which exact
   frames were marked bad or omitted and how concealment was invoked. Reuse
   the same deterministic schedule with an independently verified PLC path.

The impulse guard intervals help inspect codec delay and transient response;
they do not define which reference encoder samples map to each final LC3 frame.
Confirm that mapping from actual reference input/output lengths and options.
With unaligned inputs, record whether the reference tool pads, truncates, or
rejects the tail. Do not infer tail policy from these source files.

Synthetic signals help with exact decode comparisons, transport/channel tests,
and fault recovery. They do not establish perceptual quality or complete
Bluetooth LC3 conformance. Listening/quality evaluation also needs rights-cleared
speech, music, and environmental recordings. An analog measurement can use the
tone/channel/impulse fixtures after accounting for DAC/ADC delay, filtering,
gain and sample-clock differences; waveform equality after an analog path is
not an appropriate digital decoder correctness test.
