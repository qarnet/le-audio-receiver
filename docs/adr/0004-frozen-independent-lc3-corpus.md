# 0004: Frozen independent LC3 corpus

- Date: 2026-10-10
- Status: Proposed
- Approval: Owner directed tracked audio/reference resources and an external
  Windows generator; detailed format and execution contract await review.

## Context

Existing receiver codec anchors share liblc3 lineage with the DUT. An independent
Windows reference is now executable, but licensed vendor tooling must remain
external. Routine Linux tests need reproducible data without live Windows access.

## Options considered

- Live Windows generation in every test: fresh oracle, but network/platform and
  vendor-access dependencies make routine regression fragile.
- Untracked private fixtures: avoids publication questions but prevents shared,
  reviewable expectations and weakens provenance.
- Tracked rights-cleared inputs and frozen reference outputs with explicit
  regeneration: shared deterministic regression, with finite coverage and a
  separately reviewed generation/rights boundary.

## Decision and rationale

Use separate indexed source and reference layers. Freeze source/audio recipes,
licenses, tool identity, frame geometry, raw payload boundaries, full-block and
wrapper PCM, delay/tail policy and artifact hashes. Ordinary verification only
reads the corpus. Windows generation targets an exclusive external workspace;
import verifies the complete result before publication. Never generate expected
PCM with production decoder or silently update frozen expectations.

## Consequences

Linux regression does not require Windows or vendor binaries. New cases require
reviewed generation and provenance. Finite custom corpus is not full conformance.
PLC, transport, post-ASRC output and analog proof remain distinct boundaries.
Source licenses/attribution remain attached to derivatives; no vendor software or
prescribed third-party conformance corpus is redistributed by this decision.

## References

- [Maintained execution/rights contract](../testing/independent-lc3-resources.md)
- PB-042: approved reference identity, rights and execution
- PB-043: corpus and strict frame adapter
- PB-044/PB-047/PB-048/PB-050: downstream proof boundaries
