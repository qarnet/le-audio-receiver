# 0005: Finite frozen LC3 submission

- Date: 2026-10-12
- Status: Proposed
- Approval: Owner requested the corpus/UCA222 follow-up implementation; detailed
  socket ownership and submission-evidence contract await review.

## Context

The existing sine source intentionally keeps producing frames during transport
release. That preserves established streaming teardown, but cannot represent a
finite, independently encoded sequence with exact intended-event accounting.
Successful socket writes establish submission, not receiver delivery.

## Options considered

- Reuse the paced sine writer unchanged: retains teardown continuity, but ignores
  short/per-stream write failures and adds an undeclared tail.
- Loop frozen frames or append encoder-generated silence: keeps feeding, but
  changes the declared sequence and its continuous decoder-state expectations.
- Add an opt-in finite writer: preserves the existing source and gives the corpus
  an explicit EOF, exact datagram writes and separate submission evidence.

## Decision and rationale

Use the finite writer only for opt-in sealed corpus playback. Verify source,
profile and route before D-Bus actions or encoder loading. Validate actual
transport codec/configuration/QoS and re-read public properties before first
write. Reject missing or contradictory evidence rather than copy requested
values into a claim about negotiated state.

Own duplicate socket descriptors and use per-call nonblocking sends, without
changing the caller's descriptor flags. Stop the finite writer before transport
release/clear; the existing sine path retains its release tail. A partial Mode A
event records each stream's result and fails, without pretending accepted writes
can be rolled back. Never add container headers, freshness bytes, loops or an
encoder fallback to the LC3 payload.

## Consequences

Submission records bind session nonce, corpus identity, intended events, stream
mapping, exact payload hashes and Linux monotonic timestamps. EOF, cancellation,
backpressure and resource/publication failures have different observable results.
Linux timestamps are not controller timestamps or airtime. Physical receive
observation, freshness accounting and meaningful RF acceptance remain PB-047
work; no submission-only PASS closes that item.

## References

- [Frozen playback contract](../testing/frozen-lc3-playback.md)
- [Corpus decision](0004-frozen-independent-lc3-corpus.md)
- `scripts/bap_central_corpus.py`
- `scripts/test_bap_central_corpus.py`
- PB-047
