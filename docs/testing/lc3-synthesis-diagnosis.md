# LC3 spectral and synthesis diagnosis (PB-044)

## Reconstruct the spectrum from the encoded frames

`scripts/lc3_spectral_check.py` checks whether the 48 kHz decoder and the
independent reference disagree because of scoring, bitstream interpretation
or numerical processing. It reads a complete `decoder` comparison and the
external LC3 v1.0 specification text. Use the ordinary and instrumented builds
from the [native decoder guide](../../tests/native/lc3_decode/README.md).
Set `BT_LIBRARY` to the local Bluetooth reference library and `RUN` to an
external directory. Each output directory must be new.

```sh
python3 scripts/lc3_decode_compare.py \
  --executable "$RUN/native/zephyr/zephyr.exe" --output "$RUN/decoder"
```

The comparison exits nonzero on the known RMS failures. Check `status` in
`decoder/result.json` before continuing. The diagnostic requires `complete`
and all indexed cases, including failures.

```sh
OPENBLAS_NUM_THREADS=1 python3 scripts/lc3_spectral_check.py \
  --spec "$BT_LIBRARY/agent-reference/pdf/LC3_Specification_v1.0.md" \
  --decoder "$RUN/decoder" --instrumented "$RUN/trace/zephyr/zephyr.exe" \
  --output "$RUN/spectral"
```

The script pins the extract by SHA-256. The 14 table declarations used here
matched the original PDF text after whitespace removal (PDF SHA-256
`ad6724a660ef922db88112bf946f6e61752d7b0d999cbee42c108d0ce9e217bf`).
Keep the PDF, extract and reference tooling outside the repository.

The diagnostic reads the WAV with Python's `wave` module and recomputes
normalized RMS and maximum error in binary64. It checks both channels,
input and output hashes and the original scores. It then reads the raw frame
bits, decodes arithmetic symbols and side fields, applies residuals, noise
filling, global gain and temporal noise shaping (TNS), and runs the existing
double-precision SNS and synthesis calculations with section 3.7 tables.
Only the two frozen 96 kb/s profiles are supported. LSB mode and active
long-term postfiltering are rejected.

For each native numerical failure, the diagnostic runs the instrumented
decoder and checks that its PCM equals the ordinary output. The trace supplies
observations only. `pre_sns_max` and `pre_sns_rms` measure spectral
coefficient differences before SNS. Untraced cases have null values.
`vs_native` and `vs_reference` measure PCM differences in S16 counts.
`sine` uses equation 122 directly. `q15` rounds only the reflection
coefficients to Q15, as in the pinned liblc3 `src/tns.c`. Neither path
fits gain or delay. A completed diagnostic is not a passing decoder verdict.

At `92df14f`, both reconstructions yielded the same 57 passes and 15 RMS
failures as the production decoder against frozen PCM. The Q15 version
differed from native PCM by at most one count across 19,404 frames. These
results narrow the disagreement to the numerical outputs of the two decoders.
They do not identify a faulty codec stage in the fixed-point binary or show
that a prescribed-material threshold applies to arbitrary synthetic signals.

## Inspect synthesis using captured inputs

The optional native observer calls real SNS/IMDCT exactly once and exports exact
binary32 stage data through a separately bounded inherited FD. SDK and production
codec sources remain unmodified. This is diagnosis, not an independent whole-codec
golden or a conformance substitute.

```sh
west build --no-sysbuild -b native_sim/native/64 tests/native/lc3_decode \
  -d /absolute/external/new-trace-build -- -DPB044_SYNTHESIS_TRACE=ON
python3 scripts/lc3_synthesis_check.py \
  --ordinary /absolute/external/normal-build/zephyr/zephyr.exe \
  --instrumented /absolute/external/new-trace-build/zephyr/zephyr.exe \
  --source syn.tone_1000hz --output /absolute/external/new-diagnosis
```

The observer accepts 10 ms and 7.5 ms at 48 kHz. It captures decoded SNS
indices and signs, selected Google binary32 codebooks and gain, band limits,
pre/post-SNS spectrum, zero-padded IMDCT input, overlap before and after,
and IMDCT output.
MDI1 captures retain old IMDCT-only support; MDI2 adds paired SNS records. Order,
extent, finite values and band-limit checks reject incomplete or malformed data.
Public final PCM must remain byte-identical to the ordinary executable.

### Independent calculations and limits

The direct binary64 inverse transform uses `sqrt(2/N)` normalization, a
`2N`-sample cosine basis and a reversed window. At 10 ms, `N=480` with
300 samples of overlap and 180 zeros. At 7.5 ms, `N=360` with 276 samples
of overlap and 84 zeros. This check promotes the captured binary32 window
to binary64 and pads the analysis-window end. One-call checks use captured prior overlap;
continuous checks propagate independently from zero.

SNS reconstruction uses an independent binomial signed-L1-ball count/unranking,
L2 pulse normalization, mathematical inverse DCT-16, interpolated scale factors and
binary64 `exp2`. It conditions on decoded side information and selected Google
codebooks/gain/band limits. Agreement does not verify bit extraction or those tables
against the private fixed-point reference. Spectral coefficient errors and S16-scale
time-domain errors have distinct units.

The final store projection observes Google's binary32 half addition before integer
cast and saturation. Independent double synthesis keeps mathematical nearest-half-
away conversion. No reference delay/gain fitting or acceptance threshold changes.

For the retained 1 kHz witness, double IMDCT/overlap changes output by far less than
one S16 unit; double SNS plus synthesis does not explain the roughly 2.34-unit
reference RMS disagreement. The same project limits remain failed. Package v1.0.8
contains explicitly documented fixed-point reference V1.6.1B, not a presumed floating
reference. No vendor or DUT defect is assigned from missing intermediate reference
data. The raw-frame diagnostic above checks the inputs independently.

```sh
python3 scripts/test_lc3_synthesis_check.py -v
python3 scripts/test_lc3_spectral_check.py -v
python3 scripts/test_lc3_decode_run.py -v
```

Tests cover zero/basis/two-frame overlap, signed rounding/saturation, signed lattice
counts/unranking, synthetic scale-factor cancellation, encoded versions, order,
truncation/nonfinite values and existing native process failure controls. Native
run budgets, partial evidence, cancellation and ordinary diagnostic limits remain
enforced; stage FD is optional and absent from ordinary execution.
