# Quiet direct-PCM output diagnostic (PB-041/PB-048 preparation)

This isolated CPUAPP app links the real sink, CPU ASRC and rate converter. It does
not enable Bluetooth, volume processing, offload or the physical drift controller.
Scripted zero ppm conditions arithmetic; it is not a controller-correctness test.
Current direct UDA1334-to-UCA222 wiring remains unchanged.

## Fresh authored input and independent words

Generate a new external fixture with an unpredictable 128-bit job nonce:

```sh
python3 scripts/audio_words_fixture.py \
  --output /absolute/external/new-fixture --nonce FRESH_32_HEX_DIGITS --frames 480
```

`--frames 360` exercises the existing 7.5 ms CPU path, not new 360-frame offload.
Both epochs have different derived challenges, distinct 997/1601 Hz channels,
nonce-specific envelopes, and a nonzero first source frame. All authored samples
remain within the declared quiet 1024-count peak envelope; this is not full-scale
excitation or electrical qualification. Header/input/expected hashes remain in
`fixture.json`. Expected ASRC words come from the independent rational model,
never copied DUT output. A logical queued-silence expectation is also retained;
it does not include independently unqualified hardware startup overhead.

## Build and owned execution

Use pinned NCS and a new reviewed external build directory:

```sh
west build --no-sysbuild -b nrf54l15dk/nrf54l15/cpuapp \
  tests/target/audio_words -d /absolute/external/new-build -- \
  -DWORD_FIXTURE=/absolute/external/new-fixture
```

Root XIAO pin overlay is inherited. Diagnostic isolation disables IPC/VEVIF/VPR/HCI
nodes, constrains CPU SRAM away from retained ring/FLPR regions, and uses standard
I2S `PCLK32M_HFXO` clock ownership. Without Bluetooth/MPSL, plain PCLK32M otherwise
uses free-running HFINT. This diagnostic-only reference choice leaves production
overlay and drift tuning unchanged. Captured frequency is still uncalibrated.

The following command replaces the explicitly session-bound receiver firmware and
emits quiet valid I2S. Source/HCI board is untouched. It requires reviewed existing
bindings, safe unchanged analog load/ground, and the reviewed OpenOCD helper:

```sh
python3 scripts/audio_words_target_run.py --execute \
  --build /absolute/external/new-build --word-fixture /absolute/external/new-fixture \
  --flash-helper /absolute/local/nix-nrf-dev/tcl/nrf54l_flash.tcl \
  --session-manifest /absolute/external/session/devices.json \
  --binding tests/hil/fixture-xiao-source.local.example.json \
  --logic-driver fx2lafw:conn=FRESH_BUS.ADDRESS \
  --output-root /existing/external/output --run-id UNIQUE_RUN_ID --analog-capture
```

Do not infer probe or USB bus/address from this example. Actual probe/silicon/USB
evidence is revalidated at six checkpoints, UART opens before flash/reset, candidate
bytes are verified, and selected known analyzer USB identity is checked before/after.
The output arena is exclusive and recursively sealed after owned processes close.
Failure/cancellation retains partial evidence and uses freshly identity-checked
reset containment, not an assumed board mapping.

## Lifecycle and window verdict

The app waits idle for each compiled challenge. `word_go` owns one finite epoch;
concurrent/replayed/wrong challenge cannot implicitly overwrite another epoch.
It pushes 128 authored blocks followed by 32 silence-tail blocks, within a local
five-second budget and finite write bounds, then stops. `word_cancel` closes
admission and terminates the owned producer. Host hard containment remains necessary
for a hardware/worker failure that cannot reach stop.

The collector starts original sampling before sending `word_go` and waits for
actual received logic data. It compares the unique active window from the **first
authored nonzero frame**, so a missing first data word is not absorbed by fitted
alignment. All later captured words must match exactly. No gain fit, per-window
resynchronization or time warping. Separate idle captures observe clock quiescence
after stop; a fresh second epoch checks cold reopen continuity.

The observed pre-clock WS-high prefix has two BCLK rises, and physical initial zero
extent differs from the logical reservoir by two frames. Both remain recorded and
**unqualified**, not a full-capture geometry pass or invented hardware-prefix
constant. Strict default decoder still rejects short bounded intervals. Explicit
idle-start extraction isolates only the pre-clock zero synchronization prefix and
never accepts interior missing/extra clocks. Active-word equality does not settle
startup framing, complete output duration or presentation timing.

## Relative analog capture and controls

`--analog-capture` owns direct fixed-input UCA222 `hw:CARD=CODEC,DEV=0`, stereo
48 kHz/S16_LE, four seconds per epoch. It retains raw mixer/USB evidence before/after,
requires absence of recording gain/AGC controls, never writes mixer state, and
uses exclusive seekable WAV stdout. No microphone fallback, resampling or WAV repair.
Playback/headphone controls are not recording gain.

`relative_audio.py` reports whole-file and every 10 ms level/DC trajectory, rails,
one shared spectral window and declared-channel carrier measurements. Its search
range and spectral bandwidth are measurement domains, not product tolerances.
Fidelity/headroom, calibrated clock, nonce-envelope identity and continuity remain
ungraded; raw startup/transition transients remain in the recordings.

`--idle-control --analog-capture` records without `word_go`, checking clock-off
background separately from source/clock-on behavior. `--cancel-after-ms 250` checks
active clock followed by named cancellation and observed quiet clock. Numeric errno
values are target-libc dependent; machine-readable reason labels identify cancellation.
Neither control substitutes for data-content or timing acceptance.

Temporary diagnostics are not streaming firmware. Restore the intended receiver
role through a freshly identity-checked normal workflow before later LE Audio use.
No codec/RF/physical FLPR/absolute electrical/release qualification follows.
