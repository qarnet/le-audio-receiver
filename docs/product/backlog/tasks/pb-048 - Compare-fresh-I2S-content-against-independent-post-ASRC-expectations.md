---
id: PB-048
title: Compare fresh I2S content against independent post-ASRC expectations
status: Blocked
assignee: []
created_date: '2026-10-03 02:33'
updated_date: '2026-10-13 02:30'
labels:
  - 'size:L'
  - 'area:testing'
  - 'area:hil'
  - 'area:hardware'
  - 'area:audio'
dependencies:
  - PB-041
  - PB-044
  - PB-045
  - PB-047
references:
  - docs/development/independent-firmware-validation-research-20261003.md
priority: p2
type: tech-debt
ordinal: 45000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem
Passive analyzer captures currently establish geometry, not independently derived PCM words, fresh content or complete post-ASRC processing correctness.

### Desired outcome
Fresh identified digital output is compared against independently derived expected sample sequence/count/routing through the real production processing pipeline.

### Scope
Reuse PB-041 harness identity. Bind S2/S3 decoded reference content and S4 independent conversion with declared public gain/rate/control inputs, then decode freshly captured I2S words. Cover distinct channels and current lifecycle/offload fallback transitions with safe bounded stimulus and immutable capture evidence.

### Non-goals
Do not copy observed DUT words as golden truth, duplicate PB-041, infer DAC presence/function from driven wires, qualify analog fixtures or claim calibrated sound. Do not alter PB-013 or frozen gates. LC3-only: no LC3plus implementation, source, vectors or licensing assumptions. Preserve existing regression fixtures, frozen HIL/PCM limits and immutable evidence. No public release, Bluetooth qualification or unrelated PB-013 feature claim.

### Technical context
docs/testing/logic-analyzer-setup.md owns wiring and safety; src/audio_i2s.c owns actual output. Existing analyzer results explicitly distinguish clock/word geometry from content; current timing/rate/control observability needs refinement.
Research: docs/development/independent-firmware-validation-research-20261003.md

### Open questions
Actual word-decoder/capture identity; exposure and synchronization of public control inputs; sample alignment versus timeline discontinuities; tolerances, duration, limits and safe downstream load/mute.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Fresh PB-041-identified session/capture retains real pin/channel mapping, exact images, stimulus/reference/control identities and raw data hashes.
- [ ] #2 Real I2S words, complete sample counts and channel placement meet independently derived post-processing expectations, not captured-output golden regeneration.
- [ ] #3 Swap, missing/repeated words, flat output, truncation, wrong control history, stale/replayed capture and ambiguous alignment fail correct public-boundary checks.
- [ ] #4 Startup, stop/reconnect, reset and current supported CPU/offload/fallback transitions have correct observable output continuity/accounting within refined bounds.
- [ ] #5 Electrical safety and bounded capture/diagnostic cleanup are retained; result distinguishes digital content from presentation timing, DAC presence and analog quality.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Next independent direct-PCM lane: generate fresh nonce-authored low-amplitude stereo input and independent expected post-ASRC words before hardware actions; separate CPUAPP-only diagnostic links real sink/ASRC with explicit scripted0ppm and no Bluetooth/offload dependency. Start original passive I2S capture and UART before verified image reset/flash, compare unique complete wire window against independently predicted nonce-specific words, retain fresh silicon/USB/image/capture identities and reject stale/wrong/channel/omission/repetition controls. Own finite feeding, explicit silence tail, stop/reopen and capture evidence; software0ppm is not controller correctness. Use unchanged analog wiring and conservative declared low-level diagnostic envelope only; no absolute-voltage or full qualification claim.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-10-04 scope recovery: PB-048 waits for PB-041 fresh harness identity and safety decision, PB-044 independent PCM, and PB-047 exact fresh delivery; PB-045 is Done. No physical I2S-content claim or skip waiver.

2026-10-11 planning only: maintained independent-audio-validation-plan.md W1 conditions independent post-volume/rate/ASRC output oracle on declared input/control history and compares fresh identified I2S words separately from ADC output. Feeding observed DUT correction values to arithmetic oracle is not new controller-correctness proof. Decoder tolerances propagate explicitly; direct-PCM diagnostic isolates DSP when exact digital expectations are required. Existing PB-041/044/045/047 prerequisites remain; no new physical content acceptance or status change.

2026-10-13 independent preparation under owner-approved full follow-up scope: implement maintained host-only raw I2S word decoder and public encoded-capture controls. Verify all complete halfwords before trimming capture-edge partials, preserve I2S one-bit delay, signed16/channel mapping, raw sample positions and capture counts. Tests use independently constructed encoded samples/archives and reject interior missing/extra clocks, swapped/flat wires, malformed/truncated/chunk-reordered inputs. This is geometry/content extraction only, not fresh hardware identity, expected post-ASRC equality, physical acceptance or item readiness; PB-048 stays dependency-held. Current direct analog wiring remains unchanged; no attenuation or voltage qualification assumed.

2026-10-13 implemented host-only independent audio_word_oracle.py, strict original-sigrok i2s_words.py and selected-window exact matcher; maintained guide docs/testing/independent-i2s-words.md. Hand-derived signed truncation/rounding, volume-before-ASRC mute-boundary carry, partition invariance, identity/history/extent validation, existing evidence preservation and encoded waveform corruption/clock/chunk controls pass. Explicit real sigrok archive emitter cross-check passes; no default CI package install or silent skip. New automatically discovered exec-only audio_word_pipeline links real production volume/sink/ASRC/offload/FLPR processor and live fake I2S device; independent rational vectors compare every submitted data word for360/480 frames, gain/mute transitions, signedppm, timeout/invalid-poststate CPU fallback and recovery, and stop/reopen. All3 methods pass. First build r1 exposed native host FORTIFY optimization warnings; fixed native_simulator -O2 -Werror without disabling fortification, fresh r2 warning-free compiler build passes (known native-support notice and test entropy banner retained). Physical passive capture added optionally to maintained RF owner with selected known FX2 USB identity before/after, bounded process/sample ownership, original raw archive and word positions. r1 retained failed false WS-high assertion; NXP UM11732 section3.2 permits WS leading or trailing edge, corrected parser and added valid-leading-edge test, no geometry relaxation. Read-only real sigrok comparison on original r1 agrees on47662 paired words/23831LRpairs, including signed values/channel/one-bit-delay; original midword warning retained, not warning-free acceptance. r2 fresh0.5s capture6000000samples extracts23828LRpairs, exact Mode A90/90 per-stream RF content, six identity checks, verified evidence seal and no cleanup failures. This proves digital extraction only: no fresh wire nonce or independent expected physical output verdict, no analog or timing acceptance. Full current dirty-tree unit phase rerun r3 passes107/0/107; coverage/BSim/clean candidate and item dependency/acceptance gates remain separate. Existing wires unchanged; no attenuator/full-scale analog excitation or threshold change.

2026-10-13 owner explicitly rejects progress-only stopping: continue approved task until fully finished or genuine unfixable blocker. Added quiet fresh-nonce direct-PCM fixture generator, standalone CPUAPP real sink/ASRC diagnostic and identity-owned UART/logic runner. Two finite epochs use independent authored PCM/rational expected words, marker nonzero at first source frame, scripted0ppm, direct gain bypass,160 pushes each and silence tail. No Bluetooth/offload; diagnostic CPU SRAM constrained160KiB away from retained IPC/FLPR regions; main+sink build50560B RAM/600812B FLASH. First raw startup capture r1 has one2-clock pre-clock WS-high interval; strict full-capture geometry remains failed, all later bounded words16clocks and independent sigrok values agree. A later full-window match failed due2 extra zero frames relative logical14-block reservoir; no invented hardware-prefix constant added. Explicit idle-start diagnostic extraction records unqualified pre-clock prefix and preserves strict default; active-onset matcher requires nonzero first authored frame and unique exact expected-body start0. Initial zero extent/startup waveform remains explicitly unqualified, not silently passed. Fresh /tmp/opencode/audio-word-wire-20261013-r3 matches16470/16476 active stereo frames byte-for-byte across stop/reopen, both160 submissions clean and post-stop clock quiescence observed. Optional unchanged UCA222 direct48k/S16stereo recording adds fixed-input/no-AGC live inventory/USB before-after checks and exact4s/192000-frame WAVs; first capture attempt resource-collided analog/logic log stems and remains failed, fixed suffix namespaces and exclusive WAV stdout ownership. /tmp/opencode/audio-word-relative-20261013-r2 has both real analog captures, independent matching I2S windows and zero cleanup failures. Read-only relative analysis found expectedchannel tones but +1.4% commonfrequency shift with standalone PCLK32M/HFINT, not calibratedclock defect. Verified SDK3.4.1 standard onoff/HFXO path; changed only diagnostic isolation.overlay to PCLK32M_HFXO (productionoverlay/tuning unchanged). Fresh /tmp/opencode/audio-word-hfxo-relative-20261013-r1 completes both epochs, exact active words and captures; measured nominal-ADC tones997.023/1601.037Hz for epoch0, no rails; no calibratedfrequency/headroom/fidelity qualification. Added relative_audio.py measurements and actual encodedWAV/CLI controls3pass. FullADC nonce-envelope identity/continuity, startup causation, whole physical/FLPR/codec/analog/timing acceptance and full updated gates remain open. Receiver currently carries completed quiet diagnostic image; source board HCI image untouched. No wire/pad change, limits weakened, commits/push/Done.
<!-- SECTION:NOTES:END -->
