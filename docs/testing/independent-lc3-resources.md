# Independent LC3 resources

Product scope: PB-042 and PB-043. This lane prepares a frozen, indexed resource
suite; it does not change receiver behavior or claim complete codec conformance.
Existing same-library fixtures in `tests/fixtures/lc3/` remain unchanged.

## Contract

Source audio, exact recipes, source notices and frozen reference-generated data
are tracked in `tests/fixtures/lc3_reference/`. The resource index describes each
input's intended assertions and limits. Windows is an occasional generator, not
a dependency of ordinary Linux verification. Test runs must not regenerate or
overwrite expected data. Additions and replacements require reviewed provenance.

The owner explicitly accepted the reference EULA and authorized private native
Windows execution on 2026-10-10, then directed tracking source audio and generated
encoded/decoded fixtures. This is an owner-approved handling decision, not a legal
opinion or permission to redistribute vendor software. No vendor executable,
vendor scripts, documentation, SQAM corpus or LC3plus material belongs in Git.

Source-specific copyright licenses remain attached to derivatives: synthetic
signals and the selected music/environment recordings use CC0; VCTK speech uses
CC BY 4.0 with attribution and modification notices. Original corpus generator
code uses MIT. The whole directory is not blanket-relicensed under one license.

## Pinned reference and version distinctions

| Material | Identity and role |
|---|---|
| Selected archive | `LC3_conformance_interoperability_test_software_V1.0.8_2024-07-01.zip` |
| Archive SHA-256 | `9d99772922901e36fc76cc783b72334fda0955917b213377cc2c308ddd5854c2` |
| Selected executable | Fixed-point encoder/decoder V1.6.1B, 2021-06-17, Windows I386 |
| Executable SHA-256 | `a393dba8c0ebff212d1ccfefbbbe20898f49428572600b2af050efce81c6df24` |
| Historical script | v0.6.3 in package v1.0.8; package README associates TS.p01 |
| LC3 1.0 | Adopted specification; official page requires errata 16703 and 23224 |
| LC3 1.0.1 | Separate adopted specification; its page lists software v1.0.10 |
| Current linked test documents | TS.p5 and ICS.p1, despite older revision names in download URLs |
| TCRL | Official current shared link is labeled pkg104; exact applicable LC3 case matrix belongs to PB-050 |

The 1.0 page lists software v1.0.8; the 1.0.1 page lists v1.0.10. These are not
conflicting observations of the same page. The selected executable is a known,
hash-pinned custom regression oracle, not silently designated latest. Current
normative document links do not prove its compatibility with all later tests.
Normative numerical tolerances are not automatically acceptance limits for every
custom synthetic input. Full conformance needs its own reconciled versions,
rights-cleared prescribed inputs and complete applicable execution accounting.

## Initial geometry

Both operating points use 48,000 Hz, mono independent encoder/decoder state,
96,000 bits/s and exactly one frame block per SDU:

| Frame duration | Samples/channel | Octets/channel |
|---|---:|---:|
| 10 ms | 480 | 120 |
| 7.5 ms | 360 | 90 |

Production admission in `src/bt_bap.c` accepts 48 kHz, both durations, 20..120
octets/channel, one or two channels and one temporal frame block. The selected
points are a subset, not complete capability coverage. Stereo reference inputs
are encoded separately with independent persistent state. Mode A uses one channel
frame per stream; Mode B concatenates matching L/R frames in negotiated order.
Interleaved source WAVs are routing/analog stimuli, not inputs to this mono-only
reference executable. Explicit left-silent and right-silent combinations use the
same-length silence fixture and existing channel components.

## Expected PCM boundary

Source PCM is stimulus, not expected decoded PCM: LC3 is lossy. Preserve the
original reference container. Extract only validated frame payloads; never send
the file header or length prefixes as ISO data. Keep continuous state over a
whole sequence and reset only at declared sequence boundaries.

The reference WAV wrapper has delay compensation and source-length handling;
production decoding emits full 360/480-sample blocks. Store both wrapper-decoded
PCM and untrimmed full-block PCM, with explicit commands, measured delay and
tail policy. A normalized decoding container may change only declared signal
length to the full encoded-frame extent; retain and hash it separately. No
unrestricted cross-correlation or silent tail discard is an acceptance rule.

Initial native corpus generation verified this boundary on 72 cases and two
passes per case. Guarded-impulse calibration uniquely measured 120 samples at
10 ms and 192 at 7.5 ms. Full PCM shifted by that fixed amount, trimmed to source
extent and zero-completed where needed, exactly matched every wrapper output.
This is a measured property of the pinned reference, not an assumed DUT offset.

Compare future production PCM before volume/ASRC for codec proof. Post-ASRC I2S
and analog measurements require separate expectations. Different valid PLC
algorithms need not produce equal samples; a loss corpus must bind per-channel
events, state and policy rather than infer RF recovery from encoded input.

## Verified implementation checkpoint (2026-10-10)

Clean candidate `a0c5ccc3e15e04002bd7e6f44d3db36f9974da5a` passed the complete
canonical gate: **99 PASS / 0 FAIL / 99 TOTAL**, including coverage baseline,
coverage matrix, canonical BSim Stage 1 and mandatory ASCS lane. Existing native
coverage baseline and same-library codec fixtures were not changed.

The corpus contains 40 source stimuli, 36 mono encoder inputs and 72 frozen
reference cases, with 19,404 individually hashed encoded frames. Each case was
generated twice under the pinned native reference. The hardened runner uses
suspended creation inside a standard-user kill-on-close Windows Job Object,
bounded process/tree shutdown and bounded output draining. Real Windows controls
verified success, timeout, descendant-held-pipe failure and owner-process
cancellation; the unrelated sentinel process survived. Hardening regeneration
produced all 360 artifact files byte-identical to the first verified generation.

The 14 focused public CLI tests cover complete extraction, malformed metadata and
containers, provenance/content mutations even after hash updates, fixed delay/tail
semantics, actual stereo channel/frame order, valid retries, overwrite protection,
concurrent publication and exclusion of vendor binaries. Ordinary verification
requires neither the Windows laptop nor the executable.

Machine-specific retained raw evidence: clean gate log
`/tmp/opencode/lc3-corpus-canonical-20261010-r2.log`, SHA-256
`b4294124dad9f1ef9da2c26f86a0421af029d0cd44718f1b8c576348134cc6c0`;
native generation under `/tmp/opencode/lc3-corpus-generation-20261010-r4/`;
Windows ownership controls under
`/tmp/opencode/lc3-job-validation-20261010-18d3cm21/`. Availability of those local
paths is not guaranteed on another machine. Shared artifacts, manifests and
commands remain in the repository. Earlier offline/command-length/transport
attempts and the dirty-tree gate rejection are retained, not acceptance evidence.

This checkpoint verifies resource preparation and tooling, not production decoder
comparison, RF delivery, I2S/analog qualification, full codec conformance or release.
PB-042/PB-043 remain subject to the separate PR/human-acceptance gate. No push or
PR is authorized by the local verification commit alone.

## Rights and provenance references

- [Reference EULA](https://btprodspecificationrefs.blob.core.windows.net/eula-lc3/Bluetooth-SIG-LC3-EULA.pdf)
- [LC3 1.0, mandatory errata and v1.0.8 listing](https://www.bluetooth.com/specifications/specs/low-complexity-communication-codec-1-0/)
- [LC3 1.0.1 and v1.0.10 listing](https://www.bluetooth.com/specifications/specs/low-complexity-communication-codec-1-0-1/)
- [Current TS download](https://files.bluetooth.com/download/lc3-ts-p3-pdf/)
- [Current ICS download](https://files.bluetooth.com/download/lc3-ics-p00-pdf/)
- [TCRL package table](https://www.bluetooth.com/specifications/tcrl/)
- [VCTK v0.92](https://doi.org/10.7488/ds/2645)
- [BigSoundBank permissions](https://bigsoundbank.com/licenses.html)
- [Face The Facts, CC0](https://opengameart.org/content/face-the-facts)
