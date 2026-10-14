# LC3 conditional synthesis arithmetic diagnosis (PB-044)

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

Current observer accepts 10 ms/48 kHz. It captures decoded SNS indices/signs,
selected Google binary32 codebooks/gain, band limits, pre/post-SNS spectrum, post-SNS
480-coefficient spectrum, 300-entry overlap before/after and 480-entry IMDCT output.
MDI1 captures retain old IMDCT-only support; MDI2 adds paired SNS records. Order,
extent, finite values and band-limit checks reject incomplete or malformed data.
Public final PCM must remain byte-identical to the ordinary executable.

## Independent calculations and limits

The direct binary64 inverse transform uses normative orthonormal normalization
`sqrt(2/480)`, full 960-sample cosine basis, reversed window, 180-sample zero area,
and chronological 300-sample overlap. The observed Google 780-entry binary32 window
is promoted exactly and padded at its analysis-window end, not replaced with copied
restricted normative tables. One-call checks condition on captured prior overlap;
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
data. Upstream spectral reconstruction/reference fixed-point differences remain open.

```sh
python3 scripts/test_lc3_synthesis_check.py -v
python3 scripts/test_lc3_decode_run.py -v
```

Tests cover zero/basis/two-frame overlap, signed rounding/saturation, signed lattice
counts/unranking, synthetic scale-factor cancellation, encoded versions, order,
truncation/nonfinite values and existing native process failure controls. Native
run budgets, partial evidence, cancellation and ordinary diagnostic limits remain
enforced; stage FD is optional and absent from ordinary execution.
