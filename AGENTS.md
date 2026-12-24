# LE Audio receiver

The Seeed XIAO nRF54L15 is the only production receiver. The other XIAO
alternates between standalone HIL source and Linux HCI central. Older
nRF5340 and E83 procedures are historical.

## Choose the work

Check the private OpenProject project `le-audio-receiver` for related items,
status, dependencies and holds. Follow the [product lifecycle](docs/product/README.md).

- A direct owner request can proceed without a new item. Create one only
  when the owner asks or agrees to track the work. If an item already covers
  it, use that item. Direct requests do not bypass tracked gates.
- Start tracked implementation only from Ready. Use OpenProject or the
  `planning` MCP connection, not a local file tracker. Respect product-owned
  fields and acceptance text. Keep
  execution subtasks in the item. Retain completed and dropped history.
- For tracked Done, check criteria against evidence, pass repository gates,
  fill Final Summary and link the OpenProject transition to the work in one
  item-ID-prefixed PR. Acceptance requires merge into `main`. On rejection
  or requested changes, return the item to In Progress or Review and fix it.
- For all work, verify the approved outcome. Investigate failures, preserve
  negative results, repair the failing boundary and rerun affected gates.
  Never weaken limits, skip scenarios or substitute faults to pass. Stop
  for missing authority, inaccessible evidence or a material product or
  acceptance decision. Report what you tried and recommend a next step.
  Work approval does not authorize publication or releases.

## Before hardware access

Read the [lab procedure](docs/testing/receiver-lab.md) first. Require
explicit evidence that approval covers this host and lab, operation,
fixture and intended role, even for discovery, serial or direct diagnostics.
Never infer access from this repository, an attached board or a tool setting.
Stop and ask on uncertainty or conflict. Software sessions need no lab setup.

- Check wiring, exact image provenance and the external role binding.
  Before every target change, resolve live identity with `nix-nrf probes`
  and the project resolver. Preserve raw DP/AP/FICR and USB evidence.
  Never use fixed probe, tty or HCI mappings or family alone. Capture
  consoles before reset. Preserve immutable run directories.
- Use openocd-master only for flashing. Verify receiver CPUAPP and FLPR.
  No validated project recovery exists for nRF54L15. Never apply nRF53
  recovery. SDC/MPSL owns RADIO: never access its registers, events, IRQ
  or DPPI directly.
- Keep pairing and streaming autonomous. Follow the lab guide for
  session-bound HCI helpers, containment and cleanup. No human central.
  Standalone source qualification uses the second board separately.

## Build and validation

Use the [build guide](docs/development/receiver-build.md) for SDK checks,
commands, clangd, warning exceptions and public documentation scope.
Start at the repository root with `env -u ZEPHYR_BASE nix develop` for a
trusted flake or use an already approved direnv environment. Never grant
trust or provision dependencies automatically.

- NCS v3.4.1, bundle `8285d8ad56` only. Verify the installed source
  (default `~/ncs/v3.4.1`) against CI. Check Kconfig definitions, bindings,
  headers, samples and resolved image outputs. Never guess or mix versions.
  Keep per-image compilation databases; no global ARM target or database pin.
- Treat compiler, Kconfig assignment, boot and flashing warnings as errors.
  Keep raw logs, fix the cause or document a specific justified exception.
  Only apply the exact target-specific dispositions in the build guide.
- Discover suites with `scripts/test_inventory.py`. The complete software
  gate is `scripts/test-all.sh`. Keep `tests/coverage-baseline.json` frozen;
  measure additions separately in `tests/coverage-additions.json`. Manual
  BlueZ guest runs, physical builds and `scripts/check-build-contract.py`
  are separate. Software evidence cannot prove RF, analog, presentation,
  physical FLPR or full codec conformance.
- Before structural changes read the applicable [System HIL milestones](docs/development/system-hil-milestones.md)
  or [refactor plan](docs/development/refactor-plan.md). Before independent
  validation or migration work read [validation and evidence](docs/development/receiver-validation.md).
  Preserve vendor rights restrictions and the LC3plus exclusion. Do not
  resume completed or held items from historical notes.
- [Receiver internals](docs/development/receiver-internals.md) covers source
  ownership, timing, recovery history and hardware pitfalls. The 360-frame
  cpuapp fallback is intentional under the 480-frame FLPR contract.
  [STATUS.md](STATUS.md) records evidence, not work priorities.
- No em dashes in user-facing docs. Keep plans, progress and research in
  OpenProject. Update user or maintainer guidance for relevant changes and
  use ADRs for major decisions. Keep ticket references out of docs.
  Preserve historical evidence and do not move development or testing docs
  as part of tracker maintenance.
