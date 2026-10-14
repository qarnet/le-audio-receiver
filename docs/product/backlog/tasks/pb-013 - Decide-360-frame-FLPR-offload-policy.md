---
id: PB-013
title: Support 7.5 ms audio ASRC offload on FLPR
status: Backlog
assignee: []
created_date: '2026-09-13 01:24'
updated_date: '2026-09-24 23:17'
labels:
  - 'size:M'
  - 'area:flpr'
dependencies: []
priority: p2
type: feature
ordinal: 13000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem

At 48 kHz, 7.5 ms audio supplies 360 stereo sample frames per block. The current FLPR ASRC contract accepts 480-frame blocks only, so 7.5 ms processing falls back to CPUAPP. Playback remains functional, but this duration cannot use the FLPR ASRC path.

### Desired outcome

Support 7.5 ms audio ASRC on FLPR while preserving correct playback, existing 10 ms offload behavior, and safe ARM fallback when offload is unavailable or fails. This item now requests support rather than a choice between support and permanent CPUAPP-only policy.

### Scope / Non-goals

- Extend the ASRC offload contract and processing path to handle 360-frame input alongside existing 480-frame input.
- Cover output geometry, resampler state continuity, duration changes, and failure/recovery at public audio boundaries.
- Update tests and current user-facing limitations to match demonstrated behavior.
- Non-goals: LC3 offloading, other FLPR workload selection, broad ARM-versus-FLPR performance/energy research, or claiming offload is faster without measurements. Those research questions remain separate and have no new backlog item.
- Do not classify current functional ARM fallback as broken audio.

### Technical context

- src/audio_offload.c: asrc_validate_args() rejects input_frames different from OFFLOAD_EXPECTED_FRAMES.
- src/flpr_ring.h: FLPR_RING_PAYLOAD_MAX_INPUT is currently 480U. Capacity and accepted input length need separate consideration; a maximum need not imply a single valid length.
- src/audio_i2s.c: FLPR result validation and CPU ASRC fallback preserve the exported pre-state when offload cannot be used.
- src/flpr/CMakeLists.txt and src/flpr_audio_process.c: FLPR runs PCM ASRC, not LC3 decode.
- docs/development/refactor-plan.md, Known behavior questions kept outside refactoring: 360-frame support was explicitly deferred as a separate behavior feature after structural refactoring. No performance-based rejection has been established.
- docs/known-limitations.md section 2 and STATUS.md describe the 480-frame contract and functional 7.5 ms CPUAPP fallback.
- Existing PB-013 retained to avoid a duplicate; product direction updated on 2026-09-25.

### Open questions

- Which ring, FLPR-side validation, output-capacity, and state-transfer assumptions require changes beyond ARM-side admission?
- What exact physical-board evidence and existing audio error/deadline limits should gate acceptance? Define during refinement; do not invent numerical thresholds.
- Are any current migration changes true sequencing dependencies? Recheck before Ready.
- Why the original implementation chose a 480-only contract, beyond the documented later refactoring deferral, remains unverified.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 On physical nRF54L15 hardware, a sustained 48 kHz/7.5 ms stream demonstrably uses FLPR ASRC rather than duration-triggered ARM fallback, with correct sink sample counts, channel mapping, and PCM within agreed existing audio limits.
- [ ] #2 Public-boundary tests cover 360-frame ASRC processing and 7.5 ms/10 ms reconfiguration or restart, preserving resampler state continuity and existing 480-frame behavior without dropped or duplicated audio intervals.
- [ ] #3 When FLPR is unavailable, times out, or returns invalid output, 7.5 ms processing falls back safely from unchanged pre-state; subsequent valid processing recovers without stale results or channel/state corruption.
- [ ] #4 Acceptance records distinguish physical FLPR execution from host simulation and ARM fallback, and current documentation states the supported durations and remaining limits without claiming unmeasured speed or energy gains.
<!-- AC:END -->
