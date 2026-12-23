# Firmware release plan

> **PB-040 SDK override (2026-09-25):** Active local software builds and
> repository workflow pins use NCS v3.4.1 with toolchain bundle `8285d8ad56`;
> see [PB-040 results](ncs-3.4.1-upgrade-results.md). Earlier v3.3.0
> provenance, draft-asset hashes and hosted run records below remain dated
> facts, not evidence of a v3.4.1 hosted run or exact-artifact acceptance.
> No release or asset was changed by PB-040.
>
> **Current migration note (2026-09-25):** Active release line remains
> nRF54L15-only, with CPUAPP + FLPR factory ZIP and FR1 schema unchanged.
> E83 receiver board/helpers and production APLL have been retired on the
> uncommitted migration tree; `fw-flash-54l15` is the only normal receiver
> helper and requires freshly role-resolved `FW_NRF54L15_PROBE_SERIAL`.
> Current source/HCI fixture roles use the second XIAO sequentially, not the
> old DK/CPUNET source. Old dual-target recipes and results below are dated
> historical evidence, not active acceptance requirements. Active draft
> hashes and hosted workflow facts below are unchanged. Dirty-tree work is
> diagnostic, not new release, clean-commit, RH4 or FR4 acceptance; nothing
> is published. See `AGENTS.md` and `docs/development/pb-037-retirement-results.md`.

Status: accepted plan (FR0). Scope: publishing verified, factory-flash firmware
through GitHub Releases. This plan is documentation only; it does not add CI,
packaging code, version files, tags, releases, MCUboot, or firmware behavior.
Implementation phases FR1-FR5 are defined below.

Phase status (reconciled 2026-09-20): FR1-FR3 ACCEPTED; FR4 BLOCKED after
historical exact `v0.1.0` draft candidate failed mandatory nRF5340 mono
hardware acceptance. It served as stable harness baseline, then its GitHub
draft and assets were deleted 2026-09-19; historical FR4 evidence remains
unchanged. Failed assets were not restored or clobbered. Nothing was published.
Root `VERSION` remains `0.1.0`. PR #13 human-merged PB-031 into `main` at
`b59e1d8f99b8f4e7435c7086bfe81700007b221d`. Trusted-main workflow run
`35429538264` attempt `1` passed `test-unit`, `test-heavy (coverage)`,
`test-heavy (bsim)`, aggregate `tests`, `firmware`, and `release`, then created
active private draft release `391991202`: tag label `v0.1.0`, title
`LE Audio Receiver v0.1.0`, target
`b59e1d8f99b8f4e7435c7086bfe81700007b221d`, draft `true`, prerelease `false`,
and `published_at: null`. No `refs/tags/v0.1.0` exists. Exact assets are
`le-audio-receiver-v0.1.0-nrf54l15-xiao-factory.zip` (627096 bytes, SHA-256
`bd5fe73636b831e9b685cd20f53704fbe342be60b124f5ae5379dd7969ac9f10`),
`SHA256SUMS` (117 bytes, SHA-256
`ea653102fc318d22e0b4b5d3c7b08a05874aa435b73098ea5f65790a913398ff`), and
`release-provenance.json` (1077 bytes, SHA-256
`49ca660cc83e99a12e07982f466d5d44f64730e708f162a03582dc60fe157238`).
Provenance binds version `0.1.0`, NCS `v3.3.0`, run `35429538264` attempt `1`,
the exact SHA, and the nRF54L15-only factory ZIP. No RH4 or FR4 acceptance has
run. FR4/FR5 remain blocked until exact active nRF54L15 assets pass FR4 through
PB-007.

## Current release-line scope update (2026-09-12)

Active GitHub CI, package output, uploaded workflow artifact, draft-release
attachments, and release asset verification are nRF54L15-only. The active
factory artifact is one nRF54L15 ZIP plus its top-level `SHA256SUMS`.

nRF5340 receiver release artifacts and FR1-FR4 evidence remain historical,
including failed exact `v0.1.0` FR4 evidence. The 2026-09-12 local-helper
retention assumption is superseded by the migration note above; this scope
update does not delete or reinterpret historical records.

Current product-item ownership is
[PB-006](https://github.com/qarnet/le-audio-receiver/blob/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog/completed/pb-006%20-%20Create-replacement-nRF54L15-release-candidate.md)
for replacement candidate creation,
[PB-007](https://github.com/qarnet/le-audio-receiver/blob/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog/tasks/pb-007%20-%20Accept-exact-candidate-through-RH4-and-FR4.md)
for exact RH4 and FR4 acceptance,
[PB-008](https://github.com/qarnet/le-audio-receiver/blob/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog/tasks/pb-008%20-%20Provide-public-friendly-nRF54L15-flashing.md)
for public-friendly flashing, and
[PB-009](https://github.com/qarnet/le-audio-receiver/blob/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog/tasks/pb-009%20-%20Publish-first-public-firmware-release.md)
for human publication. Future DFU research is
[PB-011](https://github.com/qarnet/le-audio-receiver/blob/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog/tasks/pb-011%20-%20Design-MCUboot-and-signed-firmware-updates.md).
This plan retains lifecycle and historical evidence; it does not own current
item status.

## Goal

Publish factory-flash firmware binaries that public users can download, verify,
and flash without building from source. Separate this work from future
MCUboot/DFU research, which stays a distinct track.

## Product boundary

The first release track publishes factory-flash firmware only. MCUboot and
signed DFU are a separate future track and do not block useful release
artifacts. Factory-flash means the packaged images are flashed directly via
the probe/OpenOCD paths, replacing the firmware image in its address range,
with no bootloader update layer.

The current normal receiver helper (`scripts/bin/fw-flash-54l15`) programs
firmware address ranges and preserves settings and bonds; it does not perform
a clean-state erase. Any destructive
clean-state or recovery procedure (for example a full chip erase) is
separate, target-specific, and must be explicitly documented and tested
rather than implied by the release package.

## Grounding evidence

- Current NCS version is `v3.3.0` in `flake.nix`.
- Official build container tag `v3.3.0` exists at
  `ghcr.io/nrfconnect/sdk-nrf-toolchain:v3.3.0`; verified manifest digest:
  `sha256:f24d8932ff081ebcd8da9c248f4449bdabe461c0620a7a4ac9e95eb577ba2276`.
- Official GitHub Actions container guidance is
  `/home/thomas-workstation/ncs/v3.3.0/nrf/scripts/docker/README.rst`; Bash must
  be the job shell so toolchain environment variables load.
- Active release inputs: nRF54L15
  `build/nrf54l15/le-audio-receiver/zephyr/zephyr.hex` and
  `build/nrf54l15/flpr/zephyr/zephyr.hex`.
- Historical nRF5340 release inputs: `build/nrf5340/merged.hex` and
  `build/nrf5340/merged_CPUNET.hex`.
- Active nRF54L15 image measurements from the accepted build: cpuapp 531,784
  bytes; FLPR 32,668 bytes.
- Historical nRF5340 image measurements from the accepted build: cpuapp
  375,528 bytes; cpunet 146,780 bytes.
- Historical `scripts/bin/fw-flash-5340` used both nRF5340 core images;
  it is no longer a current helper.
- `scripts/bin/fw-flash-54l15` requires separate cpuapp and FLPR images and
  explicit fresh receiver probe-role resolution.
- NCS 3.3.0 supports nRF54L15 MCUboot for cpuapp only; stock FOTA does not
  update this repository's FLPR image.
- NCS 3.3.0 supports nRF5340 app/net multi-image MCUboot, but an internal-only
  layout needs two app slots plus a 256 KiB netcore secondary region. Current
  cpuapp size already exceeds the approximate resulting app-slot budget before
  MCUmgr is added. This must remain a measured research question, not a claim
  of DFU support.

## Artifact contract

The active public release artifact is one nRF54L15 ZIP. It is indivisible:
its companion images form one release tuple, and users must not mix files from
different versions.

```text
le-audio-receiver-vX.Y.Z-nrf54l15-xiao-factory.zip
  FLASHING.md
  cpuapp.hex
  flpr.hex
  release-manifest.json
  SHA256SUMS
```

Target-local `release-manifest.json` must identify, for every image:

- image role (which core and which function);
- original build path inside the CI workspace;
- packaged filename inside the ZIP;
- byte size;
- SHA-256;
- required flash order;
- project version;
- Git commit;
- NCS version;
- board target;
- schema version.

The manifest plus `SHA256SUMS` inside the ZIP protect extraction-time
integrity. A top-level `SHA256SUMS` attached to the GitHub release must hash
the downloadable ZIP so users can validate downloads before extraction.

Debug bundles (ELF, map, resolved `.config`, and `zephyr.dts`) are separate
maintainer artifacts, never mixed into the public factory ZIP.

## Build environment

Use the official Nordic v3.3.0 toolchain container pinned by digest, not a
floating tag. In the CI job:

- checkout `sdk-nrf` at tag `v3.3.0`;
- initialize/update its west manifest;
- place this application inside that workspace;
- set Bash as job shell (toolchain environment variables load only in Bash
  sessions);
- invoke repository build helpers.

Do not install J-Link in build-only CI.

## Canonical software test gate in CI (PR 11)

Every pull request and every protected `main` merge must pass the
repository's canonical software gate (currently 74 children: 71 unit
suites plus coverage-baseline enforcement, test-matrix validation, and
BabbleSim Stage 1) before the active nRF54L15 release firmware build can
start.  A failed test gate must prevent firmware packaging, artifact
upload, and draft-release creation.

Implementation (plan of record:
`docs/development/firmware-ci-test-gate-plan.md`): a distinct `tests` job
in `.github/workflows/firmware-build.yml` runs the gate exactly once
before `firmware` (topology `tests` → `firmware` → `release`, with
`release` still trusted-main-only and write-capable only there).  The
`tests` job runs on the plain `ubuntu-22.04` host runner inside the
repository's locked Nix dev shell, which provides the exact flake tools
(`gcovr 8.4`, `gcov (GCC) 14.3.0`, nrfutil, west); locked `nix-nrf-dev`
supplies `nrfutil sdk-manager` 1.16.1 from a versioned Nordic archive with a
fixed Nix SHA-256. The exact NCS v3.3.0 SDK and `911f4c5c26`
toolchain are installed into `$HOME/ncs` without CI PATH injection. An early disk
cleanup step frees only well-known preinstalled toolchain caches (the Nix
closure ~4.5 GiB plus NCS/toolchain ~4.6 GiB plus retained native build
trees exceed the ephemeral runner disk); the NCS cache is keyed
`ncs-v3.3.0-911f4c5c26` and the install step branches on its exact
`cache-hit` output, never on directory presence alone.  A west workspace
population step then runs `west update --narrow -o=--depth=1
--group-filter +babblesim` in `$HOME/ncs/v3.3.0`: the sdk-manager bundle
ships the bsim_west checkout but the root group-filter excludes the
`babblesim`-group components, leaving `tools/bsim/Makefile` (a symlink to
`components/common/Makefile`) dangling; re-enabling the group fetches every
component at its pinned revision from the imported bsim manifest (no
floating clones or ad hoc BSim URLs).  The job
verifies the committed baseline's tool first lines plus
`ZEPHYR_BASE`, the exact sdk-nrf HEAD `ba167d9f3db4abbdc9b67887ca3ea66c64f2d956`,
`nrf/VERSION` `3.3.0`, and toolchain ID `911f4c5c26`; builds the imported
BabbleSim components with fail-fast behavior
(`BSIM_BUILD_FAIL_ASAP=1 make -C "$HOME/ncs/v3.3.0/tools/bsim" everything`
plus a `bs_2G4_phy_v1` existence check); invokes `scripts/test-all.sh`
with `TEST_OUTPUT_DIR` and `BSIM_LOG_ROOT` pointing at
`$HOME/le-audio-test-results` and tees the full console output to
`test-all.log` while preserving the gate's real exit status through
`set -o pipefail`; and uploads `/home/runner/le-audio-test-results` with
the pinned `upload-artifact` action, `if: always()`, 7-day retention, and
`if-no-files-found: warn`.

Status: ACCEPTED on PR 11 at PR head `32bdc98` (hosted acceptance run
`31432411543`, 2026-08-10).  The `tests` job `93598711857` SUCCESS
(50m22s) with exact console summary `Gate complete: 65 PASS / 0 FAIL /
65 TOTAL`; the `firmware` job `93611002998` SUCCESS (6m21s) started only
after tests completed, with both production receiver builds, build
contract, version headers, packaging, verification, and artifact upload;
the `release` job `93612477731` SKIPPED as required on pull_request.
Earlier hosted attempts remain diagnosis evidence: `31422292550` failed
pre-gate on the container's gcov first-line mismatch, `31424437357`
failed the BabbleSim build on the dangling `tools/bsim/Makefile` symlink
(west-population correction `--group-filter +babblesim`), and
`31426937629` passed the exact Nix/NCS environment, coverage baseline,
matrix, and BSim Stage 1 but ended `64 PASS / 1 FAIL / 65 TOTAL` solely
because `test_enable_pairing_agent` launched a real `bt-agent` through an
unmocked `subprocess.Popen`.
Local focused checks pass (inventory 62, workflow contract 40/40,
`test_coverage_runner` 34/34, `bsim_runner` 61/61), and the full local
canonical gate on the clean implementation commit `ca55e9d` is
**65 PASS / 0 FAIL / 65 TOTAL** with unchanged coverage baseline and
byte-identical BSim pins.  The active repository ruleset `20658259`
(targets `~DEFAULT_BRANCH`, no bypass actors,
`strict_required_status_checks_policy=false`) requires status contexts
`tests` and `firmware`; `release` stays unrequired because it skips on
pull requests.  PR #11 mergeStateStatus CLEAN.  Protected-main runs,
draft-release creation, and hardware acceptance remain separate
operations and are not claimed here.

## Release lifecycle

- Pull requests and manual dispatch build and upload workflow artifacts.
- A trusted `main` push runs the accepted build/package path and evaluates the
  root `VERSION` against existing GitHub release and tag state.
- If no release or tag exists for the current version, CI may create one fresh
  draft GitHub Release from that exact trusted-main commit and its exact
  CI-built artifacts. Its `tagName` and `targetCommitish` reserve
  `v<version>`; GitHub does not create the git tag while the release stays a
  draft.
- If a release or tag already exists for the same version and `VERSION` is
  unchanged, later `main` pushes skip release creation without touching its
  pending or published release.
- If a changed `VERSION` collides with an existing release or tag, CI fails
  closed.
- Maintainers must not push release tags manually; CI owns release initiation,
  and GitHub creates the lightweight tag at the draft's stored target SHA only
  when the release is manually published. GitHub-hosted CI never publishes a
  draft automatically.
- Maintainer downloads exact draft attachments, flashes those bytes, runs
  software and hardware acceptance, records results, then manually publishes.
- A failed hardware candidate is never mutated. Product owner may delete an
  unpublished, untagged failed draft after its stable-baseline purpose ends;
  deletion preserves all historical evidence and neither publishes nor tags
  anything. Reusing that semantic version requires no existing release/tag and
  a fresh trusted-main draft from a new commit, never restoration, in-place
  clobbering, manual upload, or manual asset replacement.
- After manual publication, verify the created lightweight tag:
  `refs/tags/v<version>` must point at the release's target commit (FR5).

## Hardware acceptance

Require the canonical software gate first (the repository test gate: twister
unit tests, build contract, and BSim Stage 1 where applicable). Then flash
packaged files from the extracted active nRF54L15 release ZIP, not files from
a local build tree. Flashing the packaged images preserves settings and bonds;
acceptance verifies settings load from preserved storage, and does not imply or
require a clean-state erase.

Active nRF54L15 acceptance:

- cpuapp and FLPR images flash;
- clean boot, FLPR ACTIVE, settings load, advertising;
- mono, Mode A, and Mode B at 10 ms plus supported 7.5 ms paths;
- FLPR healthy path and accepted fallback/recovery checks;
- pairing button/LED acceptance;
- disconnect and reconnect;
- zero unexplained warnings, decode errors, I2S underruns, and stream resets.

Historical nRF5340 acceptance contract, not an active release gate:

- both app and net core images flash;
- clean boot, settings load, advertising;
- mono, Mode A, and Mode B at 10 ms plus supported 7.5 ms paths;
- disconnect and reconnect;
- zero unexplained warnings, decode errors, I2S underruns, and stream resets.

Active nRF54L15 acceptance uses the autonomous repository central
(`scripts/bap_central.py` attached via the nRF5340DK `hci_uart`). Audible
confirmation is the only permitted human observation.

## Phase structure

Phases must be small and sequential. Each phase lands independently with its
own evidence.

### FR1: package contract and packager

**FR1 ACCEPTED (2026-08-09)** at implementation commit `f3cd4c4`, with the
review-fix correction commit `1671a9f` (`fix: handle firmware packaging I/O
failures`); evidence in
`docs/development/firmware-release-fr1-results.md`.  At this phase
closeout, FR4-FR5 remained planned.

Add deterministic, stdlib-only packaging logic plus public-boundary tests. No
CI and no version choice yet. Packager takes version, commit, NCS version,
build root, and output directory explicitly. Missing/malformed inputs fail
atomically with no partial final ZIP. Repeated identical input produces
byte-identical ZIP output.

### FR2: reproducible firmware build CI

**FR2 ACCEPTED (2026-08-09)** at implementation commit `a54e17d`, with
correction commits `117bc92` (`fix: upload packaged firmware from workspace`)
and `75a8093` (`fix: export Zephyr workspace to firmware builds`); successful
GitHub-hosted run `31326612845` (job `93277895593`) at PR head `75a8093`;
evidence in `docs/development/firmware-release-fr2-results.md`.  At this
phase closeout, FR4-FR5 remained planned.

Add pinned-container GitHub Actions build, exact NCS workspace setup, both
production receiver builds, build-contract verification, package generation,
artifact upload, and checksums. Add a root Zephyr `VERSION` only after the next
release version is chosen.

### FR3: draft release publication

Add trusted-main automatic release initiation: every `main` push runs the
accepted build/package path, then a protected `contents: write` release job
creates a draft release with provenance and exact attachments when no release
or tag exists for the root `VERSION`. A `VERSION` change with an existing
release or tag fails closed; an unchanged `VERSION` with an existing release
or tag skips cleanly. This permits recovery of a deleted draft without an
artificial version detour. Drafts stay untagged: GitHub creates the lightweight
version tag only when the draft is manually published after FR4. CI never
auto-publishes.

**FR3 ACCEPTED (2026-08-09)** at implementation commit `8ef8a80`
(`ci: create draft releases from version tags`), with review corrections
`a3eef05` (`fix: validate draft release metadata checks`), `4892a6a`
(`ci: create release tags from trusted main`), `4c837af`
(`fix: verify untagged draft releases`), and `2532fea`
(`fix: detect existing draft releases`); successful one-shot draft creation
at trusted-main target `3d9a918...`; accepted merged state `b70b978...`;
evidence in `docs/development/firmware-release-fr3-results.md`.  At this
phase closeout, FR4-FR5 remained planned.

### FR4: exact-artifact hardware acceptance

Add a release-candidate acceptance procedure and evidence template. Validate
exact active nRF54L15 draft assets. Do not rebuild between download and test.

**FR4 EXECUTED 2026-08-10 AND BLOCKED.** The procedure
(`docs/development/firmware-release-fr4-procedure.md`, now historical) ran
against exact draft `367572702` (`v0.1.0`, target
`3d9a9186ec288484a637dac1dc7460319daf5e84`).  The candidate passed every
download/provenance/identity check and the nRF5340 Mode A diagnostic, but
failed the mandatory nRF5340 fresh mono row (receiver `stream_reset=225`
with 225 each of `i2s_nrfx: Next buffers not supplied on time`, `Cannot
write in state: 4`, and `I2S underrun, restarting DMA`), stopping the
matrix before nRF54L15. The exact `v0.1.0` candidate therefore **failed** FR4.
It served as stable harness baseline, then its GitHub draft and assets were
deleted 2026-09-19; historical draft ID, target, hashes, and failure evidence
remain immutable. The failed assets were not restored or clobbered, and the
deleted draft is no longer a candidate; nothing was published. The local fix
preflight (pristine builds at `5e7f502`) **passed** all six rows on both targets
but remains historical replacement-candidate preflight only, not FR4
exact-artifact acceptance. Root `VERSION` remains `0.1.0`. PR #13 human-merged
PB-031 into `main` at `b59e1d8f99b8f4e7435c7086bfe81700007b221d`.
Trusted-main workflow run `35429538264` attempt `1` passed `test-unit`,
`test-heavy (coverage)`, `test-heavy (bsim)`, aggregate `tests`, `firmware`,
and `release`, then created active private draft release `391991202`: tag label
`v0.1.0`, title `LE Audio Receiver v0.1.0`, target
`b59e1d8f99b8f4e7435c7086bfe81700007b221d`, draft `true`, prerelease `false`,
and `published_at: null`. No `refs/tags/v0.1.0` exists. Exact assets are
`le-audio-receiver-v0.1.0-nrf54l15-xiao-factory.zip` (627096 bytes, SHA-256
`bd5fe73636b831e9b685cd20f53704fbe342be60b124f5ae5379dd7969ac9f10`),
`SHA256SUMS` (117 bytes, SHA-256
`ea653102fc318d22e0b4b5d3c7b08a05874aa435b73098ea5f65790a913398ff`), and
`release-provenance.json` (1077 bytes, SHA-256
`49ca660cc83e99a12e07982f466d5d44f64730e708f162a03582dc60fe157238`).
Provenance binds version `0.1.0`, NCS `v3.3.0`, run `35429538264` attempt `1`,
the exact SHA, and the nRF54L15-only factory ZIP. No RH4 or FR4 acceptance has
run. Exact active nRF54L15 assets must pass FR4 through PB-007 before FR5;
FR4/FR5 remain blocked and nothing published. Full evidence:
`docs/development/firmware-release-fr4-results.md`.

### FR5: first useful release and closeout

Update public flashing/user docs, record evidence, publish manually, and verify
release download/checksum/flash instructions from a clean machine.

**FR5 remains planned/blocked** until a replacement candidate's exact
immutable assets pass FR4.  Nothing published.

## Future DFU track

Keep MCUboot/DFU outside FR1-FR5. Require an ADR before implementation. The ADR
must resolve companion-image compatibility, signing-key custody, rollback,
power-loss behavior, settings preservation, downgrade policy, and transport.
BLE SMP in a physically gated DFU mode is the preferred transport hypothesis,
not an accepted implementation.

Known NCS 3.3.0 constraints that bound the DFU track:

- nRF54L15 stock MCUboot updates cpuapp only, not the custom FLPR image;
- nRF5340 full app/net update is supported by NCS but the internal-flash budget
  for this firmware is currently unresolved;
- no DFU support claim exists yet;
- acceptance must include signature rejection, rollback, interrupted transfer,
  power-loss recovery, companion-image compatibility, settings/bond
  preservation, and post-update audio.
