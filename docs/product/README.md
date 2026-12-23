# Product planning

Use the private **le-audio-receiver** project in OpenProject, either in the web UI
or through the `planning` MCP connection. Check the project and user before
writing. If access is missing, ask the maintainer. Do not initialize a local
tracker or create a second ticket in another project.

OpenProject assigns new work package numbers. Search within this project
for a legacy ID such as `PB-001` before creating work. Keep that ID in
the subject. Do not allocate new `PB` IDs. Use the work package number
for new items. Qualify cross-project references with the repository name.

The [last file-based backlog](https://github.com/qarnet/le-audio-receiver/tree/d32fd223d689db3d4d1394af15e0a6f4f7272e5c/docs/product/backlog)
is historical. Original Markdown is attached to migrated work packages,
including the source revision in the filename. Keep these records and
the Git history intact. Links to old task files are evidence, not current
status. Do not restore them when merging an older branch.

## Status and priority

| Product state | OpenProject Task status |
|---|---|
| Backlog | New |
| Ready | New with `[Ready]` in the subject |
| In Progress | In progress |
| Review | In progress with `[Review]` in the subject |
| Blocked | On hold |
| Done | Closed |
| Dropped by the owner | Rejected |

Change status and the subject marker together. Remove obsolete markers.
New alone does not mean Ready. Record blockers, dependencies, acceptance
criteria and evidence on the work package. Preserve the original attachments
when editing the current description. Use Immediate for P0, High for P1,
Normal for P2 and Low for P3.

### Priority

```text
P0  urgent or actively blocking
P1  intended near-term work
P2  useful planned work; normal default
P3  speculative, conditional, or deliberately deferred
```

### Type

```text
feature     new user-visible or product-visible capability
bug         existing behavior is incorrect
research    investigation needed before an implementation decision
refactor    internal structural change, intentionally unchanged behavior
tech-debt   maintenance, build, infrastructure, or accumulated deficiency
docs        documentation is primary deliverable
```

### Size and area labels

Keep size and area in the work package description:

```text
size:S | size:M | size:L        S localized, M several components, L cross-cutting
area:<subsystem>                audio bluetooth pairing flpr clock-recovery
                                hil hardware interoperability release flashing
                                build ci testing documentation security
```

`size:*` may be absent for an early Backlog item; set it before the item is
Ready. An L item normally stays Backlog until refined or split.

### Dependencies

Use predecessor relations only for true sequencing. Link independent
related work in the description. Check legacy dependencies in the attached
Markdown before starting an imported item.

## Lifecycle

Direct owner requests can proceed without a new item. Check for existing
work first. A direct request does not override an existing item's readiness,
dependencies or holds. Start tracked implementation only from Ready.

For tracked work, check the acceptance criteria against evidence, pass the
repository gates and fill Final Summary. Link the work package to one PR
whose title starts with the item ID. Record the closure and PR together.
Acceptance is official only when that PR merges into `main`. If changes are
requested or the PR is rejected, reopen in In Progress or Review and fix it.
Review is optional, and Done does not imply a release. Only a human decides
to drop work. Record why in Final Summary and mark it Rejected. Retain
completed and dropped history permanently.

OpenProject alone owns the current product-item status, priority,
and dependencies. Existing `docs/development/` plans, results, and handoffs
remain technical context and immutable evidence where applicable. `STATUS.md`
remains the current implementation and evidence snapshot, not a second task
list. Active standalone plans and design documents should cite the relevant PB
IDs; completed or historical plans do not need conversion into Done tasks.

## Definitions

**Definition of Ready**: the problem is understandable; the desired outcome is
explicit; the scope is bounded; non-goals are stated; acceptance criteria are
observable; dependencies are known; size is set; no unresolved product question
blocks implementation; the item does not require the implementation agent to
invent product behavior.

**Definition of Review** (before entering Review): acceptance criteria are
checked from evidence; repository gates have run; Final Summary records the
implementation, validation commands, and outcomes; required user docs,
reference docs, and ADR updates are included; known limitations stay within the
stated non-goals.

**Definition of Done** (agent-reachable, PR-gated): acceptance criteria are
checked from real evidence; repository gates are green; Final Summary is filled
with validation commands and outcomes; the Closed work package is linked to
one PR titled with the item ID. Official acceptance requires that
PR to be merged into `main`.

**Blocked** requires a concrete external or technical obstacle in Implementation
Notes. An underspecified item is not Blocked; it remains Backlog.

**Work in progress**: the default soft limit is one In Progress item for this
single-owner project unless parallel work is explicitly intended.

## Section ownership

**Product-owned** (implementation agents may not silently change; refinement
may change only when explicitly requested): title, priority, status, type,
the Problem, Desired outcome, Scope, and Non-goals sections of the Description,
and acceptance-criteria text.

**Execution-owned**: Implementation Plan, Implementation Notes, Final Summary,
acceptance-criteria checkbox state, and validation evidence.

**Shared metadata** (correctable when repository inspection proves the initial
classification wrong; corrections remain visible in task history): size/area
labels and dependencies.
