---
id: PB-043
title: Generate independent LC3 reference vectors and strict frame adapter
status: Review
assignee: []
created_date: '2026-10-03 02:33'
updated_date: '2026-10-10 17:55'
labels:
  - 'size:M'
  - 'area:testing'
  - 'area:audio'
dependencies:
  - PB-042
references:
  - docs/development/independent-firmware-validation-research-20261003.md
priority: p2
type: tech-debt
ordinal: 40000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem
Existing LC3 payload/PCM anchors originate from the same liblc3 lineage as the DUT. Official reference files carry headers and lengths and cannot be transmitted directly as raw ISO SDUs.

### Desired outcome
Reproducible independently encoded raw LC3 streams and reference-decoded PCM have sealed provenance and a strict validated frame/container adapter.

### Scope
Use approved S1 tooling and authored deterministic PCM. Initially cover current 48 kHz, 10 ms/120 bytes and 7.5 ms/90 bytes per channel with continuous state and distinct L/R. Preserve original PCM, reference container, extracted frames, decoded PCM, state/reset history, alignment/delay/padding and generation identities.

### Non-goals
Do not generate expected output with the DUT, silently rebaseline old fixtures, widen frame budgets/sample rates, or publish tool/audio/derived artifacts without the S1 rights decision. LC3-only: no LC3plus implementation, source, vectors or licensing assumptions. Preserve existing regression fixtures, frozen HIL/PCM limits and immutable evidence. No public release, Bluetooth qualification or unrelated PB-013 feature claim.

### Technical context
tests/fixtures/lc3/gen_fixtures.c, portable-oracle-manifest.json and stateful-reference-manifest.json own existing regression provenance. External LC3_Reference_Binary/Readme.txt describes the private test container; tests/bsim/client/src/bsim_tx.c consumes raw frame bytes.
Research: docs/development/independent-firmware-validation-research-20261003.md

### Open questions
Selected reference container/version; approved storage/redistribution and retention; generation interface; authored signal recipe; exact delay/padding and manifest schema. Decide during refinement.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Approved independent tools generate both initial duration/geometry streams with continuous state; raw payloads exclude container/header/length bytes and maintain exact channel/frame order.
- [x] #2 Repeated generation with identical authored input, seed, configuration and pinned tools produces the same sealed artifacts, or documents and resolves a reference repeatability failure before acceptance.
- [x] #3 Adapter rejects invalid headers, geometry, inconsistent frame lengths, truncation, unsupported configuration and provenance/content mismatches without emitting accepted partial output.
- [x] #4 Manifest binds input recipe/hash, tool and normative versions, codec shape, frame/sample counts, state history, alignment/delay/padding and payload/PCM hashes; existing same-library corpus remains retained.
- [x] #5 DUT output cannot overwrite expected reference data, and artifact use/storage complies with the approved rights contract.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Import reviewed source archive into separate tests/fixtures/lc3_reference/source namespace, preserving source licenses, provenance and authored recipes. Add stable resource IDs, intended assertions, coverage limits and routing combinations. 2. Harden generators against accidental overwrite and add public CLI source validation. 3. Implement strict pinned container parser/extractor with source/tool/content validation and exclusive atomic publication; cover invalid headers, geometry, truncation and provenance errors through actual encoded files. 4. Implement bounded configurable SSH/SFTP Windows generation under standard user, with external executable SHA pin and private logs. Generate every mono source at both initial profiles twice; retain original and normalized decoding containers, raw frames, wrapper/full-frame PCM and explicit state/delay/tail policies. 5. Verify native repeatability, all artifact hashes, source relationships and full-block PCM semantics before repo import. 6. Add dynamic CLI regression tests and negative controls; run applicable repository gates without touching frozen coverage/PCM/BSim baselines. Record results, remaining separate proof boundaries and pending PR acceptance. No commit or push unless requested.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-10-04 scope recovery: PB-043 waits for PB-042 approved independent LC3 tooling and rights before vectors or adapter can be accepted. No reference execution, vectors or skip waiver claimed.

2026-10-10 owner explicitly requested corpus import, coverage indexing and Windows reference generation. PB-042 technical dependency is verified and recorded in maintained guide; its PR-gated acceptance remains pending in Review, so paired work must retain that boundary. Refined initial scope: 48 kHz, 10 ms/120 bytes and 7.5 ms/90 bytes, existing rights-cleared starter audio plus derived silent-channel routing combinations, continuous per-channel state, strict v1.0.8 container extraction, source/reference manifests and read-only Linux corpus verification. Generate both wrapper PCM and full-frame untrimmed PCM with independently verified delay/tail semantics. Existing same-library fixtures untouched; no production decode comparison, hardware or complete conformance acceptance in this item.

2026-10-10 source/import checkpoint and external access blocker: imported reviewed starter into tests/fixtures/lc3_reference/source with source-index.json and generated INDEX.md. Inventory is 40 canonical stimuli (27 synthetic plus 13 prepared real WAVs), 36 mono encoder inputs and distinct-L/R, left-only and right-only source combinations. Licenses and original native excerpts retained; LC3.exe/vendor scripts remain external. Safety-adapted synthetic generator reproduced 27 WAVs and manifest byte-identically under Python 3.13 and 3.12. Added strict public CLI parser/extractor, sealed source verification and configurable standard-account SSH/SFTP generation workflow. Ten focused CLI methods passed, including malformed container/header/length/geometry/provenance rejection, valid retry, existing-output preservation, concurrent publication, source corruption/path/rights/intent controls and generator overwrite protection; matrix checker 0 errors/0 notes. Broad scripts unittest discovery passed 388 tests. Adapter also accepted and extracted actual previously generated pinned 48 kHz/10 ms reference container with exact payload boundaries. Native corpus generation attempt stopped at SSH setup: 192.168.178.20 returns No route to host and neighbor resolution failed. DNS also advertised 192.168.178.51; same approved host-key alias used for a retry, also No route to host. Local interface/default gateway are healthy and gateway ping passed. Laptop wake/network reconnection or current reachable address is required; no new corpus reference data generated/imported, no delay calibration or repeatability acceptance claimed. Failed attempt retained at machine-specific /tmp/opencode/lc3-corpus-generation-20261010-r1 without complete.json. Continue after access returns using new exclusive output root; verify all 72 cases twice, raw/full/wrapper PCM and fixed delay/tail semantics before importing reference files. Full canonical/hosted acceptance remains pending; no commit/push/Done transition performed. Existing owner edits and original external archive preserved.

2026-10-10 access restored: PQ-required SSH to original approved Windows endpoint succeeds as lc3-test. Resume full native corpus generation into a new exclusive external run; prior failed attempt remains immutable.

2026-10-10 verified implementation: all 72 mono-source/profile cases generated twice under pinned standard-user Windows execution. Each case retains original container, extracted raw frames, normalized full-decoding container, untrimmed full-block PCM and delay-compensated wrapper PCM. Guarded impulse uniquely measured 120/192 samples at 10/7.5 ms; fixed delay and source-length/zero-tail relation matched every case. Hardened Windows runner starts suspended inside kill-on-close Job Object, bounds output drain and stops owned descendants; actual Windows success, descendant-held-pipe failure, timeout and owner-process cancellation passed while unrelated sentinel survived. Second complete run with hardened ownership produced all 360 artifact files byte-identical to first verified corpus; metadata-only context annotation records selected specification/test-version distinctions. Manifest/artifact consistency, actual Mode A/B channel/frame/PCM order and malformed metadata/rights/content negative controls passed 14 focused CLI methods; broad Python scripts suite passed 392 tests. The first full dirty-tree canonical attempt passed 95 unit children and BSim Stage 1 but correctly refused coverage baseline enforcement without a clean exact commit; dependent coverage-matrix input was absent and retained ASCS parent was not created. No waiver applied. Owner now explicitly authorizes scoped local commit and clean detached verification, with unrelated WIP preserved and no push/PR. Pending clean-candidate gate will precede Review, not a PR-gated Done claim.

2026-10-10 clean verification complete: implementation commit a0c5ccc3e15e04002bd7e6f44d3db36f9974da5a passed full canonical gate 99 PASS / 0 FAIL / 99 TOTAL in clean detached worktree. Coverage baseline/matrix, BSim Stage 1 and mandatory ASCS lane passed without waivers; existing baseline and same-library fixtures unchanged. Retained raw log SHA-256 b4294124dad9f1ef9da2c26f86a0421af029d0cd44718f1b8c576348134cc6c0. Corpus holds 72 cases and 19404 hashed frames; native hardened runner generation and owned-process controls passed. All 360 artifact bytes matched earlier verified generation; source-index digest 88b35cdbabb41ea84aea0998f5e375017c23f87dd1263a9e9b1065f51536c51d, reviewed reference-index digest 1897650612461582dc59c7aff2667270e037a4980a0cef82d513f4728b42e1ea. Owner authorized local corpus-only commit and clean gate, not push/PR. Therefore Review, not Done; PR-gated acceptance and all downstream production/hardware/conformance proof remain separate.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented indexed rights-cleared source/reference corpus in tests/fixtures/lc3_reference with 40 stimuli, 36 mono inputs, 72 two-duration cases and 19404 frame hashes. Preserved native containers, exact raw extraction, full-block and wrapper PCM, source licenses/recipes/tool and normative context, per-channel continuous state and measured delay/tail policy. Added public read-only verification/index/layout/extract CLI, exclusive generation and suspended-start standard-user Windows Job Object ownership. Native repeatability and lifecycle controls passed; 14 focused CLI tests and full clean a0c5ccc canonical 99/0/99 passed. Suite README/INDEX/REFERENCE and docs/testing/independent-lc3-resources.md own maintained use and evidence; ADR 0004 remains Proposed. Reference executable/vendor software excluded and existing same-library/coverage baselines unchanged. Implementation locally verified, awaiting separately authorized PR and human acceptance. No production decoder comparison, RF/I2S/analog, complete codec-conformance or release claim.
<!-- SECTION:FINAL_SUMMARY:END -->
