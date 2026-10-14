---
id: PB-025
title: Qualify stereo analog capture fixture
status: Backlog
assignee: []
created_date: '2026-09-13 01:24'
updated_date: '2026-10-13 02:30'
labels:
  - 'size:L'
  - 'area:hardware'
dependencies: []
priority: p3
type: feature
ordinal: 25000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
### Problem

No qualified simultaneous stereo capture path exists for receiver analog output
acceptance.

### Desired outcome

Qualified stereo fixture freezes identity, measurement metadata, thresholds,
and defect sensitivity.

### Scope

- Acquire and electrically qualify simultaneous stereo capture path.
- Freeze identity, pad, mismatch, ALSA metadata, and thresholds.
- Verify swap, loss, duplication, leakage, clipping, truncation, drift, and
  dropout defects fail correct metric.
- Retain two clean 130 s captures.

### Non-goals

- Treat purchase alone as acceptance.
- Claim calibrated fidelity.

### Technical context

See docs/development/system-hil-milestones.md SA0 and future stereo feedback
extension.

### Open questions

Capture hardware selection and frozen qualification thresholds.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Simultaneous stereo capture path is electrically qualified.
- [ ] #2 Identity, pad, mismatch, ALSA metadata, and thresholds are frozen.
- [ ] #3 Deliberate swap, loss, duplication, leakage, clipping, truncation, drift, and dropout defects fail correct metric.
- [ ] #4 Two clean 130 s captures pass.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-10-11 planning only: UCA222 functional stereo capture and BLE mono-tone smoke now exist, but are not qualified capture. The maintained independent-audio-validation-plan.md follow-up A0 lane requires observed fixed-input/no-AGC binding, actual DAC/supply and reviewed symmetric attenuation pad per existing SA0 contract, calibration/defect sensitivity and two clean 130 s captures. Headphone volume does not control input gain; prior direct low-level capture does not prove full-scale headroom. Source-specific limits and measurement uncertainty must freeze before candidate acceptance. Backlog/readiness unchanged; no new hardware work performed.

2026-10-11 execution-preparation evidence: live USB reports 08bb:2902 PCM2902; existing audio-group membership verified and sg audio enables read-only ALSA inventory without host group/permission changes. Live direct endpoint resolves as CODEC device 0. amixer contents shows PCM Playback Switch/Volume and Capture/Playback Channel Map, but no capture gain, capture switch or AGC controls. This supports explicit fixed-input policy design, not electrical qualification. Actual current DAC model/supply, pad circuit/component values and common-ground wiring still need fresh physical evidence before excitation; no full-scale or new analog capture run performed. PB-025 remains Backlog, not qualified or Ready.

Owner wiring declaration: DAC AUX output connects directly to UCA222 RCA recording input through an AUX-to-RCA adapter. No attenuation pad declared; treat connection as unattenuated for electrical review. UCA222 physical headphone-volume knob is not recording-input gain. DAC breakout model/supply and reviewed attenuation/headroom remain unresolved. No new excitation or full-scale acceptance authorized by this declaration.

Owner identifies connected DAC as UDA1334. Current declared return path is UDA1334 AUX output directly through AUX-to-RCA adapter into UCA222 recording inputs. Breakout implementation, supply voltage and output coupling/headroom still need verification; do not apply PCM5102A 2.1 V RMS example as this fixture measurement. No attenuation pad declared. Preserve existing reviewed symmetric >=10 dB SA0 qualification requirement; no full-scale excitation or capture qualification claimed.

2026-10-12 datasheet review corrects earlier generic overload concern: manufacturer UDA1334ATS specification gives typical full-scale 900 mV RMS at VDDA=3.0 V, scaling with analog supply; 3.3 V implies nominal 990 mV RMS, not PCM5102A 2.1 V RMS. Behringer UCA222 manual gives RCA input maximum +2 dBV (about 1.26 V RMS), input impedance about 27 kOhm. This establishes no apparent nominal-level incompatibility for the declared direct UDA1334 path, not measured supply/headroom or qualified analog acceptance. No wiring change or new excitation performed. Existing SA0 reviewed pad/qualification and human-frozen measurement requirements remain separate; no automatic product-contract change.

2026-10-12 execution boundary: accepted system-hil-milestones.md lines593-596 still requires reviewed enclosed channel-symmetric physical pad with at least10dB attenuation, measured mismatch/loading and frozen fixture metadata. Owner-declared current UDA1334-to-UCA222 connection has no pad. Nominal DAC/ADC levels do not demonstrate unsafe direct wiring, but nominal compatibility does not satisfy this unchanged product qualification requirement. Agent cannot install or measure absent physical pad, and cannot silently replace the approved fixture contract. Owner decision required: retain pad requirement with reviewed physical pad provision, or explicitly authorize reviewed direct-input qualification contract for this UDA1334 fixture. No requirement/threshold changed; PB-025 remains Backlog pending refinement. Independent RF/software work progressed separately.

2026-10-12 owner selected Review direct-input contract. Drafted Proposed ADR0006 and docs/testing/uca222-direct-input-qualification.md; this is authorization to develop/review replacement, not acceptance of direct fixture, numerical thresholds or silent repeal of SA0. Independent read-only review verified manufacturer .9Vrms typical at3.0V/1kHz/25C/5kOhm, supply scaling, UCA222 +2dBV/27kOhm and headphone-only volume. Review refinements preserve polarity/frequency-response checks, RMS/peak/DC/crest-factor/transition domains, human threshold freeze and actual load/coupling evidence. UDA1334ATS minimum3kOhm load and100Ohm series requirement above50pF capacitive load must be checked against actual breakout/cable/parallel loads, not assumed Adafruit schematic. Same uncalibrated DAC-to-ADC loop cannot independently prove absolute headroom or attribute DAC-versus-ADC clipping. Proposed envelope table names independent voltage/reference measurement and uncertainty. Actual output-network/supply/load evidence and independent analog measurement capability remain missing; low-level/relative-loop diagnostics cannot close electrical qualification. PB-025 stays Backlog and approved SA0 pad requirement stays binding pending explicit replacement approval. No new analog excitation, full-scale capture or threshold waiver.

2026-10-13 owner direction: keep current direct UDA1334-to-UCA222 connection unchanged while owner researches future attenuation/measurement options. Continue independently executable software/RF/I2S and bounded relative analog diagnostics under existing safety envelope. No attenuator installation, blanket full-scale qualification, threshold relaxation or approval of Proposed ADR0006 follows. Absolute electrical headroom and unresolved output-network/supply evidence remain explicit qualification limits, not reasons to stop independent work.

2026-10-13 actual bounded relative analog work proceeds with unchanged direct connection: owned UCA222 fixed-line directhw48k/S16stereo4s recordings, real USB/card/mixer evidence before-after, no capturegain/AGC controls or mixer writes, exact192000frames, WAVs unrepaired. Raw source job and independently matched physical active I2S words retain nonce/image identity; sourcepeak<=1024 signedcounts, not full-scale excitation. relative_audio.py reports wholefile/10ms levels, rails, shared spectralwindow and expectedchannel carrier measurements with qualified=false and continuity_evaluated=false, not frozen product thresholds. PCLK32M standalone no-BT diagnostic clock ranHFINT ~+1.4% relativeobserved; diagnostic-only standardHFXO request control gives997/1601 nominalADC estimates as intended, not calibratedclock/voltage proof. Relativecapture resource logcollision fixed, failedattempt preserved. No attenuator, wiring change, electricalqualification or approval of Proposed ADR0006. PB-025 stays Backlog pending actual missing qualification/refinement requirements.
<!-- SECTION:NOTES:END -->
