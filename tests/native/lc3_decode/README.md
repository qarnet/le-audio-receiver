# Independent production LC3 decoder lane (PB-044)

This host lane links the unmodified production decoder, stream session, Mode A
assembler, sequence tracker and statistics to the installed NCS liblc3. It does
not encode expected data or replace codec calls. The session observation occurs
at `audio_volume_apply` entry, before volume; the test sink does not run ASRC or
DMA. These exclusions are deliberate, not end-to-end acceptance.

## Run

From the repository's pinned NCS development shell, use a new external build and
result directory for each retained candidate:

```sh
west build --no-sysbuild -b native_sim/native/64 tests/native/lc3_decode -d /absolute/new-build
python3 scripts/lc3_decode_compare.py \
  --executable /absolute/new-build/zephyr/zephyr.exe \
  --output /absolute/new-results
python3 scripts/lc3_decode_compare.py --mode session \
  --executable /absolute/new-build/zephyr/zephyr.exe \
  --output /absolute/new-session-results
python3 scripts/lc3_decode_compare.py --mode direct \
  --executable /absolute/new-build/zephyr/zephyr.exe \
  --output /absolute/new-library-results
python3 scripts/lc3_decode_controls.py \
  --executable /absolute/new-build/zephyr/zephyr.exe \
  --output /absolute/new-controls
python3 -m unittest discover -s scripts -p test_lc3_decode_compare.py -v
```

The comparison validates the complete sealed source/reference inventory before
execution, feeds finite raw frames, retains actual stereo PCM and raw runtime
diagnostics, and rejects existing result directories. `--check-pcm` analyzes an
existing stereo S16 file for exactly one `--source` and `--profile`, without
claiming DUT execution. No output may go inside the reference corpus.

Use the same executable for all three runs. The `direct` diagnostic calls the
linked `lc3_decode` for each valid frame. Compare `actual_pcm_sha256` for each
source and profile with the decoder and session runs to isolate any differences
introduced by the receiver. The independent PCM remains the scoring reference.

## Diagnose synthesis arithmetic

Build a separate instrumented executable. Use a short synthetic case because
the trace has a 4 MiB limit. For example, run the 1 kHz case at both durations.

```sh
west build --no-sysbuild -b native_sim/native/64 tests/native/lc3_decode \
  -d /absolute/new-trace-build -- -DPB044_SYNTHESIS_TRACE=ON
for profile in 10ms 7p5ms
do
  python3 scripts/lc3_synthesis_check.py --profile "$profile" \
    --source syn.tone_1000hz \
    --ordinary /absolute/new-build/zephyr/zephyr.exe \
    --instrumented /absolute/new-trace-build/zephyr/zephyr.exe \
    --output "/absolute/new-trace-$profile"
done
```

The checker requires identical PCM from the ordinary and traced builds.
It recomputes spectral noise shaping (SNS), the inverse transform and overlap
in double precision using the captured input spectrum, side information,
codebooks and window. A successful command means the diagnostic completed.
Read `double_SNS_synthesis_vs_normal` and `double_SNS_synthesis_vs_reference`
in `result.json` for the two separate comparisons. This calculation cannot
validate the shared inputs or establish whole-codec conformance.

To check the spectrum before SNS, use the [raw-frame diagnostic](../../../docs/testing/lc3-synthesis-diagnosis.md).
It takes the complete decoder report, the instrumented executable and an
external specification extract. It reconstructs the spectrum without using
the observed coefficients, side data, codebooks or window as inputs.

## Comparison contract

Compare the full continuous S16 output to `pcm-full.wav`, including final frame
padding. No shift, gain fitting, wrapper trim, window resynchronization or oracle
regeneration. Mono output must duplicate channels exactly. All-zero reference
cases/channels remain exactly silent even where a numerical tolerance could admit
noise. Mixed-content source zeros do not imply decoded silence because codec
history and ringing remain meaningful.

For normalized differences `(dut-reference)/32768`, report RMS, maximum absolute
difference (MAD), first differing sample and exact sample count. Adopted research
comparison uses the Bluetooth v1.0.8 conformance script's `k=14` decoder defaults:

- RMS <= `2^-13 / sqrt(12)`; exact integer equivalent `3 * sum(error^2) <= 4*N`.
- MAD <= `0.00148`; integer S16 maximum difference therefore <= 48.
- Both checks must pass. Zero RMS uses `zero_error: true` and JSON `rms_db: null`,
  not a non-finite JSON number.

Each scored case in `result.json` links to a `frame_errors` file. Its array follows
the original frame order, including padding. For frame `i`, the first sample is
`i * samples_per_frame`. Each entry records the sum of squared S16 differences,
the largest absolute difference and its first zero-based sample position in the
whole stream. An exact match has a null `peak_sample`. Use these values to locate
errors. The pass criteria still apply to the entire stream.

Source: *LC3 Conformance and Interoperability Test Software v1.0.8*,
`LC3_Conformance_Interoperability_Script/conformanceCheck.py`, decoder defaults
and `compare_wav`, and `rms.c` normalization. Unlike that prescribed SQAM
procedure, this lane compares custom full-block PCM without independently
source-fitting each decoder's output. It is **custom regression**, not normative
conformance. Published defaults do not establish universal applicability to
arbitrary tones. Numeric failures stay failures; they require diagnosis and
reviewed applicability, never automatic tolerance widening.

## Controls and scope

The controls lane checks real helper/direct-library/session output equivalence,
continuous-state sensitivity, stop/reopen cold-start recovery, distinct L/R and
silent-channel Mode A/B routes, and one-channel PLC isolation/interval extent.
Independent numerical route metrics remain separate and can fail even when
routing controls pass. PLC samples are not compared against a different
implementation's concealment waveform.

The omission controls skip the midpoint receive callback. For mono and Mode B,
they test a sequence gap across timestamp wrap, a cadence gap with contiguous
sequence numbers and a gap visible to both detectors. Each must produce one
concealed interval before the next valid interval. A backwards timestamp with
contiguous sequence numbers is a separate control: the receiver rebases without
synthesizing a block. Its PCM must match decoding just the delivered frames.

For Mode A, the right channel arrives first with a 100 us timestamp offset.
Each side takes a turn missing one callback across wrap. The trace records the
input event that triggered each output block, so the two blocks at recovery
share an event number. The check compares the entire PCM history against
explicit loss on that side and clean decoding on the other. Reconnect runs
initialize the session once at boot, close and reset it, then reopen it.
Mode A leaves a right half pending at disconnect. All three modes must
reproduce the cold-start PCM on the second pass.

The CLI tests challenge PCM-word corruption, sample shift, truncation/extra
samples, wrong channel, unknown source and existing-output preservation through
actual files and processes. The harness checks rejected configuration and SDU
geometry followed by valid retry, plus receive rejection after close/reset.

`-DPB044_STRICT_FP=ON` is a compiler-isolation build only: it appends
`-fno-fast-math -ffp-contract=off` to liblc3 without editing SDK source. It must
not replace the production-flags verdict. Native runner optimization keeps Nix
libc fortification valid; compiler diagnostics remain errors. The documented
native-only SDK support notice and fake-entropy banner remain visible.

This lane is not yet part of the canonical gate. PB-044 owns integration,
remaining failure diagnosis and actual-target evidence. No RF, physical
FLPR/IPC, I2S, analog, presentation, full codec-conformance or release proof.
