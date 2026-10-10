# Independent LC3 resource suite

Product scope: PB-042/PB-043. Source corpus and future reference outputs are
separate layers. Existing same-library fixtures in `../lc3/` are not replaced.

## Navigation

- [Resource index](INDEX.md): stable IDs, actual inputs and intended assertions.
- [Frozen reference index](REFERENCE.md): all 72 available cases, frames,
  sample extents, padding, measured delay and direct artifact links.
- `source-index.json`: machine-readable source inventory, recipes, rights,
  hashes and routing combinations.
- `source/synthetic/`: deterministic source PCM, exact integer recipes and CC0 notices.
- `source/real_audio/`: native excerpts, lossless speech PCM, prepared input
  channels, exact conversion manifests and source-specific attribution/licenses.
- `reference-index.json` and `reference/`: created only by complete verified
  reference generation. Absence means no generated reference matrix is available.
- [Tool/version/rights contract](../../../docs/testing/independent-lc3-resources.md).

## What is available

There are 40 canonical source stimuli: 27 synthetic WAVs and 13 prepared real
WAVs from seven selections. Of these, 36 are mono reference-encoder inputs; four
are interleaved stereo routing/analog stimuli. Each is 48 kHz, signed 16-bit PCM.
The initial reference matrix has two profiles, 10 ms/120 bytes and 7.5 ms/90
bytes per channel, both 96,000 bits/s. A complete matrix therefore has 72 cases.

Aligned synthetic clips use 43,200 samples, aligned to both durations. Deliberate
tail cases use 43,217 samples. Real inputs retain their measured lengths, rather
than being silently padded to a codec boundary. Stereo reference generation uses
exact mono channel components. Left-only and right-only cases are indexed source
combinations, not duplicate WAVs. Layouts test Mono, Mode A and Mode B separately.

## Routine Linux verification

From repository root:

```sh
python3 scripts/lc3_reference.py index --root tests/fixtures/lc3_reference
python3 scripts/lc3_reference.py verify --root tests/fixtures/lc3_reference --sources-only
python3 scripts/lc3_reference.py verify --root tests/fixtures/lc3_reference
python3 scripts/test_lc3_reference.py -v
python3 scripts/lc3_reference.py layout --root tests/fixtures/lc3_reference \
  --profile 10ms --route distinct_lr --output /absolute/external/new-layout
```

Full verification fails if the reference matrix is absent/incomplete. It checks
the exact source-index binding, tool pin, complete profile/source pairs, artifact
and per-frame hashes, raw extraction, full-block extents, licenses and fixed
wrapper-delay/tail relation. Hashes detect inconsistency; provenance still relies
on reviewed generation records, not hashes as proof of authorship.

The complete initial reference matrix is now tracked: 72 cases, each generated
twice natively under the standard Windows account, with all four native artifacts
byte-identical. Full-block PCM and raw extracted frames are additionally verified
locally. Guarded-impulse calibration measured 120 samples of wrapper delay at
10 ms and 192 at 7.5 ms; this fixed relation matched every case, including partial
source tails. No production decoder or hardware result is implied.

`layout` exports Mode A L/R streams, interval-wise Mode B `[L][R]` payloads and
full-block interleaved reference PCM. Routes are `distinct_lr`, `left_only` and
`right_only`. It validates the whole frozen corpus first and publishes only into
a new external directory. Channel PCM stays derived from independent mono
reference decoding, not from the DUT. Layout integrity is tested on actual frozen
frames and PCM; it is not a Bluetooth transport execution claim.

No command above runs Windows or regenerates expectations. Source generators
require explicit new output directories and reject existing destinations:

```sh
python3 tests/fixtures/lc3_reference/source/synthetic/generate_signals.py \
  --output /absolute/external/new-source-build
```

The generator uses only integer arithmetic and fixed CORDIC/PRNG constants.
Archive source data and repository safety adaptations are distinguished by the
origin and generator hashes. Review a reproduction before changing canonical data.

## Explicit reference generation

The Windows executable is already provisioned externally by its authorized
owner. Use a standard account, approved SSH host key and private key file:

```sh
python3 scripts/generate_lc3_reference.py \
  --root tests/fixtures/lc3_reference \
  --output /absolute/external/new-reference-run \
  --host WINDOWS_HOST --user STANDARD_USER --identity /absolute/private/key \
  --remote-exe 'C:\external\private\LC3.exe'
```

No downloads or installations occur. Executable SHA-256 must match the maintained
pin and Windows token must be non-administrative. Each mono source/profile is
generated twice from a fresh process, maintaining state within the whole sequence.
Owned native processes have a 30-second limit. SSH/SFTP operations are bounded.
Private command logs stay outside Git; they may include workstation paths and
vendor notices. Failed runs retain evidence and do not produce `complete.json`.

If laptop address changes, `--host-key-alias APPROVED_KNOWN_HOST` can reuse its
already approved host-key identity. Strict checking remains enabled; this does
not trust a different machine or accept a changed key. Keep laptop awake and
network-connected for generation.

`corpus/` contains proposed data; only a verified complete matrix may be imported
in a reviewed change. The tool never writes directly into the repository. Original
containers are preserved. Normalized decoding containers differ only in declared
signal length, allowing full-frame, untrimmed `-dc 0` output alongside original
wrapper PCM. A guarded impulse measures a unique oracle-only delay; that fixed
policy must match every other case without fitted shifts. No decoder-under-test
output can serve as reference PCM.

## Boundaries and licenses

Original generator/preparation code and documentation use MIT; generated
synthetic samples use CC0. Music/environment selections use CC0. VCTK speech and
derivatives use CC BY 4.0; retain license, attribution and change notices. There
is no blanket relicensing. The reference executable, vendor scripts/docs and
SQAM corpus are excluded. Source rights do not establish performer endorsement.

These are custom regression resources, not complete Bluetooth conformance,
perceptual-quality proof, RF delivery, post-ASRC accuracy or analog qualification.
Loss schedules are separate, and different valid PLC implementations need not
produce identical samples. Raw codec PCM comparisons belong before volume/ASRC.
