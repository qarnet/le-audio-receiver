# Independent audio validation results, 2026-10-14

This report records measured results on `feature/independent-lc3-corpus` before
its checkpoint commit. It is not product acceptance or another live task ledger.
The item files under `docs/product/backlog/` own status, dependencies and remaining
work. The active scope is the corpus and UCA222 follow-up section of
`docs/development/independent-audio-validation-plan.md`.

## Scope and implementation

The changes add real production decoder/session comparisons, finite frozen LC3
submission through the session-bound Linux HCI central, bounded admitted-SDU
observation, an independent post-volume/ASRC word oracle, strict I2S decoding,
isolated direct-PCM diagnostics, fixed-input UCA222 capture and relative audio
measurement. The private SQAM lane adds independently generated reference data
and separate native and physical CPUAPP comparisons.

Existing production regression fixtures, the original 72-case independent
corpus, frozen HIL/PCM limits and `tests/coverage-baseline.json` remain unchanged.
New trace sources have separate coverage-addition records. Diagnostic tracing is
off by default. These changes do not enable 360-frame FLPR offload, qualify an
analog fixture, approve proposed ADRs, merge a PR or publish a release.

Maintained execution contracts:

- `docs/testing/frozen-lc3-playback.md`
- `docs/testing/independent-i2s-words.md`
- `docs/testing/lc3-synthesis-diagnosis.md`
- `docs/testing/private-sqam-decoder.md`
- `docs/testing/uca222-direct-input-qualification.md`
- `tests/native/lc3_decode/README.md`
- `tests/target/lc3_decode/README.md`
- `tests/target/audio_words/README.md`

## Decoder and session results

The original frozen corpus completed all 72 cases through the real native
production decoder and real session boundary. Each run retained **57 numerical
passes and 15 RMS failures**. All MAD checks passed. Correctly ordered strict-FP
compiler isolation reproduced the same 57/15 verdict. Physical selected CPUAPP
cases reproduced the tone failures. The failures remain failures; no case was
removed and no limit was widened.

The 1 kHz source has peak amplitude 8192 S16, about -12.04 dBFS, not full-scale
rail amplitude. Independent binary64 SNS/IMDCT diagnostics did not explain the
vendor-reference residual. They condition on observed Google decoder inputs and
tables, so they are stage diagnostics, not an independent full-codec oracle.
The root cause and applicability of SQAM-derived limits to custom synthetic
inputs remain unresolved in PB-044.

The separate private SQAM lane used nine prescribed excerpts, pinned portable
SoX 14.4.2 Win32 preparation and the approved pinned Windows LC3 reference.
Every reference case ran twice. Containers, full-decode containers, wrapper WAV
and full-frame WAV were byte-identical across both native reference runs.

| Boundary | Cases | Result |
|---|---:|---|
| Native production decoder | 18 | 18 pass |
| Real native production session | 18 | 18 pass |
| Physical nRF54L15 CPUAPP decoder | 18 | 18 pass |

These comparisons cover 48 kHz, 96 kbit/s, 10 ms and 7.5 ms, with full continuous
untrimmed output and final padding. They use unchanged exact RMS and MAD checks,
no fitted shift or gain, exact frame/sample extents and mono channel duplication.
The physical matrix retained 108 ordered identity checkpoints, byte-verified
images, per-frame output CRCs, zero unexpected PLC/errors and zero cleanup
failures. Independent rehashing verified every child artifact manifest and the
exact 18-case inventory. This subset is custom regression, not complete normative
decoder conformance.

The first physical SQAM attempt used DK console routing and timed out with an
empty UART capture. That failed run remains separate. The successful matrix uses
the documented XIAO target, and the run owner now refuses a mismatched board
target before hardware action. A native attempt against an older executable also
failed its event-extent check and remains separate from the successful fresh build.

## RF, wire and analog results

Six later finite RF rows covered mono, Mode A and Mode B at both durations.
Those rows observed all intended payloads, 90 events per stream at 10 ms and 120
at 7.5 ms, with clean resource closure. Earlier Mode A losses remain recorded.
The successful content rows do not establish trace perturbation, loaded runtime,
deadline headroom or a universally lossless RF link. PB-047 remains open.

The independent word oracle and production volume/sink/ASRC/offload composition
tests cover both 360- and 480-frame input, signed correction, mute/gain, fallback,
recovery and stop/reopen. Passive I2S decoding agreed exactly with the real sigrok
decoder on 47,662 retained words. Quiet direct-PCM physical runs matched two
fresh active word windows and verified clock quiescence after stop. Separate
360-frame, idle and cancellation observations remain retained.

An isolated diagnostic originally ran PCLK32M from HFINT, producing a measurable
frequency offset. Its HFXO-controlled rerun matched the expected carrier region.
This changed diagnostic clock selection only, not production clock recovery.
The startup capture still contains an unqualified short pre-clock interval and
extra zero frames. Active-window matches do not qualify whole-stream startup.

Fixed-input UCA222 captures retain live USB/ALSA identity, actual mixer inventory,
complete stereo S16 WAVs and capture diagnostics. Relative reports measure
channel carriers, RMS/DC and rail samples. They do not establish calibrated
gain, absolute headroom, nonce-envelope continuity, clock uncertainty or media
presentation latency. The owner kept the existing direct AUX-to-RCA connection
unchanged. The proposed direct-input qualification contract is not accepted;
the existing pad/two-clean-130-second qualification requirements remain unchanged.

## Software verification and limits

| Check | Verified result |
|---|---|
| Python script discovery | 471 tests pass |
| Coverage-runner behavior controls | 67 tests pass |
| Native trace core/adapter/registered shell | Seven methods pass |
| Coverage, report-only | 51 traces generated and merged |
| Numeric coverage population | 40 files, 5192/5640 lines, 2352/3160 branches, 390/390 functions |
| Test-matrix checker | 0 errors, 0 notes |
| BSim Stage 1 | Original 17 scenarios, 26 runs pass |
| Mandatory ASCS lane | Pass; BSim phase aggregate 2/0/2 |
| Whitespace check | `git diff --check` passes |

The full dirty-tree gate attempt retained its failures. Baseline enforcement
refused the dirty worktree, the subsequent matrix lacked coverage output, and
ASCS retained-link setup refused a missing external output directory. Later
report-only coverage, matrix and correctly rooted BSim checks passed. They do
not replace clean exact-commit baseline enforcement. No clean canonical or hosted
acceptance is claimed by this report.

Native builds retain the documented SDK unsupported-native-SoC notice and
test-only fake-entropy banner. New compiler/Kconfig warnings are not waived.
gcovr's internal-function filter is relaxed only for the existing LTV guard and
the SDU trace suite so real `__wrap_*` behavior enters coverage. Other suite
filters and the frozen baseline remain unchanged.

## Evidence identity and availability

The following are machine-local evidence locations verified during this work.
They are not setup prerequisites, committed artifacts or a promise of remote
availability. Recheck their presence before any later use. Raw captures, private
graph data, SQAM recordings and rights-restricted reference tools remain external.

| Evidence | Local location or identifier | SHA-256 when recorded |
|---|---|---|
| Private SQAM preparation | `/tmp/opencode/sqam-reference-20261013-r1/preparation.json` | `4402ea4ba3c792cbcf86e72f3daf9fd139ff7358a4da2807637fe997f0275aa8` |
| Native decoder SQAM results | `/tmp/opencode/sqam-score-20261013-r2` | Per-case records retained |
| Native session SQAM results | `/tmp/opencode/sqam-session-score-20261013-r1` | Per-case records retained |
| Physical SQAM matrix | `/tmp/opencode/sqam-physical-matrix-20261013-r1/matrix.json` | `e67d5fc6bc41d97686c5038da10d2b35a73bbf4e862fbcf8d567a10ce9e9d710` |
| RF and passive wire rows | `/tmp/opencode/pb047-radio-20261012-r1` | Child manifests retained |
| Coverage diagnostic | `/tmp/opencode/independent-sqam-diagnostics-20261013-r1/coverage-r3` | Run manifest and reports retained |
| Failed dirty full-gate log | Local tool-output identifier `tool_1346d17c10017q8FzBrXdsCjfj` | `fef1f33ded7656dda1ee26e2010ee290f0f9f98601b62bff889975189ad11e24` |

The quiet I2S/ADC diagnostics and synthesis evidence are indexed by PB-025,
PB-044, PB-047 and PB-048 Implementation Notes. The final physical SQAM image is
a standalone CPUAPP diagnostic. It is not receiver streaming firmware. Any
later physical run needs fresh identity and role provisioning.

Historical framework completion-head CI was rechecked through GitHub while
preparing this report. These are earlier framework results, not CI for the new
corpus branch changes:

| Item | Successful completed run | Exact head |
|---|---|---|
| PB-045 | `37129791162` | `80d82d0e83c67975195a069ab5b51476ec03eb68` |
| PB-052 | `37142616924` | `364de1969c658dbc77e094fe6160a4f1dc241961` |
| PB-046 | `37159891387` | `ad7fd8eaeb162ebf52a6cc3d7269de9d04fbe571` |

Their decisions, model boundaries and candidate gate evidence remain in their
completed backlog items and linked result reports. Earlier PB-051 physical
parser baseline identity records still exist locally under
`/tmp/opencode/pb051-ltv-physical-baseline`, including initial, pre-flash and
post-test records. That historical baseline is not fresh ASCS or device identity
evidence. Its image/UART hashes and 2/1/3 outcome remain in
`docs/development/pb-051-ascs-results-20261005.md`.

## Remaining acceptance boundaries

PB-044 still owns the custom numerical failures and reviewed comparison
applicability. PB-047 owns RF perturbation/runtime qualification. PB-048 needs
fresh LC3 post-ASRC physical matching with declared control history. PB-025 and
PB-026 need electrical characterization and qualified analog limits/captures.
PB-049 needs delivery/presentation measurements with clock uncertainty. PB-050
owns complete applicable independent decoder conformance.

These items are not declared Done by a checkpoint commit or branch push. Proposed
ADRs remain Proposed. Local recording/reference execution permission does not
establish redistribution rights. Human merge, hardware qualification and public
release remain separate decisions.
