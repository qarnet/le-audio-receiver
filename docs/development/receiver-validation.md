# Receiver validation and evidence

Paths start at the repository root. Apply the [product lifecycle](../product/README.md)
and [lab authorization](../testing/receiver-lab.md) before acting on a plan.

## Plan of record

`docs/development/system-hil-milestones.md` is the accepted plan of record
for the System HIL track (revised 2026-09-11): nRF54L15 is the only production
receiver target, the 10 ms RH3 transport/runtime matrix is accepted at clean
commit `8123b94`, 7.5 ms was reinstated after RH3-7p5 closure, receiver
transport limits are frozen and runner-enforced, and reruns are the
fix-validation mechanism. RH4 waits for exact candidate archives.
`docs/development/refactor-plan.md` remains the accepted plan of record for the
refactoring track R0–R10. Read the applicable one before structural changes.
`docs/design.md` remains the historical architecture and evidence document, not
an active structural plan.

Historical software, coverage, matrix and CI counts are retained in
`STATUS.md` and item result reports, bound to their revisions. Discover current
unit suites through `scripts/test_inventory.py`; run `scripts/test-all.sh` for
the complete software gate. Canonical BSim stays 17 scenarios / 26 runs;
the additive ASCS matrix stays 60 cases / 65 render phases / 259 exchanges /
269 response records. `tests/coverage-baseline.json` remains frozen; new code
uses separately measured `tests/coverage-additions.json` entries, never a waiver.
Manual BlueZ guest execution is separate from the automatic canonical gate.
Physical builds and `scripts/check-build-contract.py` run separately.

Known behavior question (see `STATUS.md`): nRF54L15 360-frame (7.5 ms) calls
fall back to cpuapp ASRC because the FLPR payload contract is 480 frames
(`FLPR_RING_PAYLOAD_MAX_INPUT == 480U` in `src/flpr_ring.h`).  Witnesses:
`tests/unit/audio_i2s` `test_offload_reject_360_input_falls_back` pins the
exact 360-frame caller fallback; `tests/unit/audio_offload`
`test_asrc_invalid_frames` pins general non-480 rejection (its current
concrete input is 240); `tests/unit/flpr_ring` MAX_INPUT assertions pin the
480 contract.  Not a new failure and not permission to implement 360-frame
offload.

### Independent-validation work

Backlog owns current status, priorities and dependencies. Read completed-item
summaries and maintained guides in `docs/testing/ascs-protocol-regression.md`,
`docs/testing/isolated-bluez-host-lane.md` and
`docs/testing/external-test-result-accounting.md` before resuming work.
Proposed decisions live in `docs/adr/README.md`. Do not resume completed items
or dependency-held work based on dated execution notes. Agents never publish.

### Validation boundaries

Selected framework scope is PB-041 through PB-053. Backlog owns holds and
dependencies; read it before starting work. LC3plus stays excluded. Windows
access does not authorize accepting vendor terms or redistributing reference
tools, corpus or derived output. Physical tests require fresh fixture identity,
safe wiring and exact image provenance. Software/model evidence does not prove
RF, analog, presentation, physical FLPR or full codec conformance.

### Audio validation and fixture-identification continuation

For the analyzer/audio-testing track, start with:

1. `docs/testing/logic-analyzer-setup.md`: sole current analyzer wiring declaration,
   fresh-session identity, capture templates, electrical safety and DAC-presence limits.
2. `docs/development/independent-audio-validation-plan.md`: proposed independent
   codec/ASRC/transport/presentation tests, timestamp ledger and BLE clock mapping.
3. PB-041 in `docs/product/backlog/tasks/`: separate fixture-identification work.
   Backlog owns status/readiness; documentation is not implementation or acceptance.

Project `opencode.json` advertises `le-audio-resources`, `nix-nrf-dev` and active
`ncs` references. The external resource library's `README.md` indexes authored
research and searchable vendor extracts. Keep PDFs, archives, vendor tools and
generated extracts there; do not copy them into this repository without a specific
need and rights review. Historical research may target v3.3.0; current SDK pin wins.
Do not bulk-load the library as startup instructions. Read relevant files on demand.
These documents do not authorize hardware actions beyond existing safety rules.
The earlier separate PB-019 pause is historical: explicit final-migration
direction resumed qualification, and clean v3.4.1 HCI evidence now exists. Do not
treat the audio research handoff itself as approval for unrelated new features.

### Migration evidence

Migration outcomes and limits live in
`docs/development/nrf54l15-migration-verification-results-20261001.md`,
`docs/development/nrf54l15-source-batch-guard-results-20261001.md` and
`docs/development/nrf54l15-flpr-fresh-reload-results-20261001.md`.
Read the backlog and live PR for current acceptance. Dated image hashes,
board roles and external paths are not fresh identity or artifact availability.
Keep failed evidence separate from later clean verification; local migration
completion is not analog, exact-release-asset or publication acceptance.

## Completing an approved investigation

Product-owner direction (2026-09-24): carry approved goals through to verified
completion. Research, diagnosis, grounded software changes, fixture repairs,
regression tests, and expansion of the technical investigation are part of
the job. Stay within approved scope, including the lab and host limits.

- A hard blocker is an obstacle the agent cannot resolve with available
  authority, tools, access, or evidence, or a necessary decision that would
  substantially change the intended product or what acceptance proves.
- A failing test, unfamiliar controller behavior, additional research, or a
  need to fix production code is not by itself a hard blocker. Investigate,
  identify the faulty boundary, fix it, and rerun the relevant gates.
- Earlier plans or handoffs that underestimated the necessary work are not
  permission barriers. Record evidence and necessary technical scope updates
  transparently, then continue toward the approved product outcome. Do not
  silently rewrite product requirements or historical evidence.
- Preserve intended capabilities and meaningful acceptance. Removing audio
  transmission because it fails, skipping failing scenarios, weakening limits,
  or substituting a different fault merely to obtain a pass is not a fix.
  Escalate if completing the goal requires such a material product or
  acceptance change, rather than a grounded repair.
- Exhaust reasonable investigation and repair paths before escalating. A
  blocker report must identify the specific missing capability, access, or
  consequential decision, with evidence and a recommendation. Do not turn
  routine engineering work into a request for permission to do more work.
- When the user requests silence until a hard blocker, continue without
  routine progress reports or approval requests. Report verified completion
  or a genuine hard blocker, not ordinary intermediate failures.

This authority does not waive explicit safety boundaries, hardware identity
checks, immutable evidence, required validation, or commit and PR rules.
