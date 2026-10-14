---
id: PB-047
title: Prove fresh exact LC3 SDU content and per-stream delivery
status: In Progress
assignee: []
created_date: '2026-10-03 02:33'
updated_date: '2026-10-13 10:12'
labels:
  - 'size:L'
  - 'area:testing'
  - 'area:hil'
  - 'area:bluetooth'
dependencies:
  - PB-043
references:
  - docs/development/independent-firmware-validation-research-20261003.md
priority: p2
type: tech-debt
ordinal: 44000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem
Aggregate valid/PLC/error counters do not establish exact transmitted versus received encoded bytes or reject stale session evidence.

### Desired outcome
Fresh session-bound valid LC3 delivery has an exact intended/received payload and sequence ledger with explicit loss/fault accounting.

### Scope
Use independently validated S2 content at source and real receive observation boundaries for mono/Mode A/Mode B. Bind immutable images/session/stimulus identity, sequence and content. Design freshness without inserting incompatible headers into LC3 payloads. Distinguish accepted/enqueued sends from receiver delivery.

### Non-goals
Do not infer on-air success from sent callbacks, require lossless RF by silently changing frozen gates, duplicate PB-041 pin identity, or treat byte delivery as decoded/analog/presentation proof. LC3-only: no LC3plus implementation, source, vectors or licensing assumptions. Preserve existing regression fixtures, frozen HIL/PCM limits and immutable evidence. No public release, Bluetooth qualification or unrelated PB-013 feature claim.

### Technical context
hil/source/core/hil_source_signal.c, hil/source/app/src/hil_source_app.c, src/audio_stream_session.c, scripts/hil/receiver.py and scripts/hil/session.py. Existing BSim transport hashes are useful software witnesses, not independent new physical payload identity.
Research: docs/development/independent-firmware-validation-research-20261003.md

### Open questions
Receive observation/retention design; byte/hash trust and collision policy; stimulus/session freshness challenge; valid metadata placement; handling declared loss, duplicates/reorder and bounded diagnostics overhead.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Fresh intended and received valid SDU evidence matches exact content, stream/session identity and declared ordering for mono/Mode A/Mode B, with immutable image/source/oracle provenance.
- [ ] #2 Loss/fault events are explicitly accounted for; source acceptance/completion is not substituted for peer delivery, and existing frozen transport gates remain unchanged.
- [ ] #3 Deliberate omission, duplication, reorder, corruption, wrong stream/session and stale/replayed evidence fail the correct content/accounting boundary.
- [ ] #4 Freshness mechanism preserves valid LC3 SDU formatting and bounded lifecycle/resource ownership; malformed diagnostics and timeout/cancel/restart fail safely.
- [ ] #5 Acceptance includes fresh physical peer evidence, not only synthetic logs or simulator traces, and makes no decoded PCM, timing or analog claim.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Add read-only frozen corpus selection and finite checked datagram writer, before endpoint/device actions, with actual socket traffic tests for mono/Mode A/Mode B, EOF, partial per-stream failures, cancellation/backpressure and artifact preservation. 2. Add opt-in central CLI integration and exact profile-aware endpoint capabilities/config/QoS; preserve sine path and existing cleanup ownership. 3. Add bounded receiver observation plus fresh session intent/receive accounting without altering LC3 payloads or frozen RF gates. 4. Run focused and existing central regressions, applicable gates and fresh physical peer controls, retaining image/corpus/stream/session hashes and submitted-versus-delivered distinctions. Do not accept source writes as peer delivery; do not alter PB-041 physical identity or paused PB-051 scope.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-10-04 scope recovery: PB-047 waits for PB-043 independent reference content and fresh physical prerequisites before per-stream peer delivery acceptance. No simulator or send-completion substitution and no skip waiver.

2026-10-11 planning only: maintained independent-audio-validation-plan.md T1 proposes first opt-in frozen-corpus Linux HCI playback mode, preserving current sine path. Validate finite indexed input before acquisition, check exact writes/per-stream failures and EOF, retain session/image/content/event identities and use real receive-side observations rather than submission callbacks. Existing writer currently has unchecked short writes/per-FD errors and release-tail behavior unsuitable for exact finite delivery. No encoder fallback or silent stateful looping; standalone accepted HIL signal remains unchanged. Status/dependencies unchanged.

2026-10-12 owner requests full follow-up implementation and continuation. PB-043 technical corpus prerequisite is locally verified at a0c5ccc (99/0/99), with PR acceptance still pending in Review; do not infer Done. Refine finite source side first: opt-in sealed corpus/profile/mode selected before D-Bus or native encoder loading; preserve existing sine default. ISO datagram writes must be atomic and exact, with per-stream submission/error accounting, fixed finite EOF, no loop or undeclared release tail, bounded cancellation and caller-owned descriptors. Actual endpoint negotiation must match selected 10 ms/120-byte or 7.5 ms/90-byte per-channel geometry and acquired MTU. Source evidence remains submission only; fresh physical receive observation/session accounting is mandatory for item acceptance and will follow. Software byte-delivery work is independent of PB-044 unresolved numerical research; owner-approved full plan permits its independently sequenced lane without treating numerical failures as pass.

2026-10-12 source-side implementation checkpoint: added sealed FrozenSource and finite datagram writer, opt-in central CLI selectors/verify-only mode, profile-specific LC3 endpoint responses and actual codec/configuration/QoS validation plus current transport-property refresh before first write. No encoder is loaded in frozen mode; payloads exclude wrappers and do not loop or append a release tail. Duplicate socket descriptors and per-call nonblocking sends preserve caller flags, with stop-before-release/clear ownership. Per-event/per-stream submission ledger retains intended/submitted counts, exact payload hashes, nonce and Linux monotonic times; no on-air or peer-delivery verdict. Actual local packet traffic passes both durations/all modes, EOF, partial Mode A failure, cancellation, backpressure, existing-evidence and failed-thread-start controls. Fixed inherited partial-Acquire cancellation/late-reply FD leak and cleanup continuation after stage failure; actual taken descriptor closure and valid profile retry are tested. Current source tests 8/8, endpoint suite 60/60, existing session suite 33/33 and broad script suite 416 tests pass. Protected owner WIP hashes and frozen corpus/gates unchanged; no commits/push/PR. ADR 0005 remains Proposed; maintained contract docs/testing/frozen-lc3-playback.md labels source-only boundary. Receiver observation/fresh physical delivery accounting, live BlueZ frozen-mode run, whole canonical gate and item acceptance remain unfinished.

2026-10-12 receiver continuation: added acceptance-only audio_sdu_trace core/adapter/shell and source arm barrier. Raw buffered prototype exceeded CPUAPP 160 KiB RAM by 37428 bytes; no production buffers, stacks, supported modes or limits were reduced. Reworked physical retention to nonblocking SEGGER RTT streaming with whole-record skip/dropped counters, 90-second local expiry, nonce ownership and CRC-protected metadata/payload. Physical trace-enabled CPUAPP+FLPR builds at /tmp/opencode/pb047-receiver-trace-20261012-r2 use RAM 163572/163840 bytes; original defaults remain disabled. Native storage/state suite passed four tests including virtual expiry, arena/record overflow, exact copy, stale generation and nonce ownership. Exact SDK/Core lookup disproves TX/RX sequence-number equality; receiver ISOAL timeline advances independently of Linux writes. Matcher uses unique complete payload occurrence identity, verifies observed receiver relation across run and reports ambiguous repeated silence as unavailable. Added noise_vs_envelope transport route using existing sealed cases without altering corpus manifests. Five actual encoded accounting tests pass, including first/last erasures, corruption, duplicate/reorder, wrong stream, stale nonce, incomplete export and repeated-silence ambiguity. Initial operational source attempts failed due probe ownership/readiness/console API integration; all raw attempts retained, no skip acceptance. Fresh physical 10 ms mono delivered 90/90, Mode A L 90/90 and R 88/90 (missing logical indices 57 and 66 retained), Mode B 90/90. Fresh 7.5 ms mono/Mode A L/R/Mode B each delivered 120/120. Exports have zero dropped/oversize/expired counts. Short content mapping is not production PLC/runtime, instrumented perturbation, full gate, I2S/analog or timing acceptance. Permanent runner, post-run identity/evidence sealing and complete relevant regression/gates remain unfinished; no Done transition or commit/push. Source and receiver roles were explicitly provisioned using fresh session /tmp/opencode/pb047-radio-20261012-r1/devices.json; no role is inferred from historical tty order.

2026-10-12 continued RTT ownership repair: synchronous exclusive evidence-file claim prevents startup race and preserves existing files; owner cannot restart after close; overflow retains exact bounded prefix and reports failure. Startup partial-log collision, server exit, actual loopback data, close/repeated close, byte flood, silence deadline and EOF controls pass through real subprocess/TCP/files, not mocked recv. Binary-to-common-export tests reject every truncation and every single-byte corruption plus duplicate record and wrong nonce. Focused RTT/delivery suite12 tests passes. These are host capture/encoded accounting controls, not new physical RF runs or full PB-047 acceptance. No commit/push.

2026-10-12 maintained owner now implemented in scripts/lc3_radio_run.py: immutable manifest/exact fixture binding, fresh dual-probe resolution, preopened UART, byte verification of both receiver images and source HCI image, per-build ELF RTT symbol, source barrier, bounded system-manager ownership, six checkpoints, cancellation cleanup, recursive checked evidence seal. Initial r1 completed capture but flat HIL finalizer rejected nested attachment; r2 recursive seal incorrectly compared read-updated atime; both attempts retained unchanged, not finalized acceptance. Recursive sealer now checks stable identity/write metadata and actual reloaded tree, with real nested-file/mutation/add/remove/symlink/exclusive-preservation tests. Outer 120-second multirow command canceled maintained-7p5ms-stereo_b-r1 before readiness; cancellation evidence sealed and no owned system service/OpenOCD/btattach/central process remained. Corrected RTT log checks exposed actual SIGTERM/libusb shutdown errors in some old rows, including original modea-r1/mono-7p5-r1/modeb-7p5-r1 and maintained10ms Mode A/7p5ms Mode B. Those raw rows remain diagnostic, not warning-clean acceptance. Fixed graceful OpenOCD shutdown through parent-owned stdin Tcl pipe, no network RPC/GDB/telnet; signals only forced fallback and fail the capture. Latest maintained-mono-r5 and graceful-{10ms-stereo_a,10ms-stereo_b,7p5ms-mono,7p5ms-stereo_a,7p5ms-stereo_b}-r1 all complete exact delivery90/90 or120/120 per stream, warning/error-free RTT logs, six checkpoints, zero cleanup failures and verified recursive seals. Earlier losses remain recorded (maintained10ms Mode A index6 each side; maintained7p5ms Mode A right42/102); no lossless-RF or threshold claim. Full runtime/preamble/tail, instrumentation perturbation, complete gates and independent I2S/analog/timing acceptance remain unfinished; accepted=false explicit. Broad script suite433 tests passed before final graceful shutdown change; its focused real process/socket/encoded suite7 tests then passed, with binary truncation/each-byte corruption controls plus warning/deadline/EOF/flood tests. No commit/push/PR or Done.

2026-10-12 final verification of this checkpoint: full scripts unittest discovery433 tests passes after graceful-shutdown repair; git diff --check passes. No remaining lc3-radio system services. Exact-content matrix latest six rows complete, all required image byte checks and fresh identities retained; full item remains In Progress, with runtime/perturbation and downstream acceptance outstanding. No commit/push.

2026-10-13 maintained owner gained optional bounded passive I2S window with fresh explicitly selected known FX2 USB identity and raw archive preservation; current direct analog wiring unchanged. passive-words-20261013-r2 complete exact Mode A delivery90/90 on eachstream,6000000 logic samples,23828 decoded LRpairs, six fresh identities, verified seal, zero cleanup failures. No wire-nonce, expected physical output, runtime/perturbation or analog claim. Full unit phase initially interrupted at600s during long clock_loop after45 completedchildren; no horizon shortened. Longer r2 reported107/0/107, but review found test_lc3_delivery.py lacked direct unittest entrypoint, so canonical Python child had runzero methods despite prior unittest discovery runningfive. Added entrypoint, verified direct5/5, reran entire official unitphase r3:107 PASS/0 FAIL/107 TOTAL including actualfive deliverymethods. No skip, baseline change, commit/push or Done.

2026-10-13 repository integration repaired without changing production behavior or excluding new diagnostic sources from coverage. Added trace core/adapter/shell inventory and explicit delegated boundary descriptions. Existing native trace suite now executes actual registered shell commands through shell_execute_cmd/dummy backend, verifies encoded payload/CRC and invalid-input valid retry, and checks adapter admission-result forwarding/payload ownership with a controlled downstream result; real admission/RF remains separate physical evidence. Added clear/query invalid/stale/busy/extent/recovery controls. Seven native methods pass, no compiler/Kconfig warnings. gcovr default __ prefix filter had hidden the real diagnostic adapter wrapper; relaxed only audio_sdu_trace trace, alongside existing ltv_bounds exception, not all suites, with maintained filtering/report regression controls. Report-only 51-trace coverage-r3 at /tmp/opencode/independent-sqam-diagnostics-20261013-r1: numeric 5192/5640 lines, 2352/3160 branches, 390/390 functions, 40 files; test-matrix 0 errors/0 notes. Separate additive reference records cover three new diagnostic files; frozen baseline SHA remains unchanged. BSim phase passed both mandatory children, original 17 scenarios/26 runs and ASCS lane, retained under same diagnostics root. Original full dirty-tree gate attempt retained at tool_1346d17c10017q8FzBrXdsCjfj SHA-256 fef1f33ded7656dda1ee26e2010ee290f0f9f98601b62bff889975189ad11e24: unit children passed, clean-commit coverage enforcement refused dirty tree, consequent matrix lacked coverage, and ASCS retained-link setup refused missing output root. Those failures were not waived; corrected report-only/root-scoped diagnostics are not clean-commit acceptance. Local commit authorization remains required before exact-commit baseline gate. Current full Python script suite 471 tests passes. No commit, push or PR.
<!-- SECTION:NOTES:END -->
