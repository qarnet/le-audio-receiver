# 0006: Measured direct-input capture qualification

- Date: 2026-10-12
- Status: Proposed
- Approval: Owner selected "Review direct-input contract" on 2026-10-12.
  This authorizes development and review, not fixture acceptance or automatic
  replacement of the approved SA0 pad requirement.

## Context

PB-025 must qualify the declared UDA1334 AUX-to-RCA connection into UCA222.
The current connection has no attenuation pad. The approved System HIL plan
requires a reviewed, enclosed, channel-symmetric pad of at least 10 dB.

That generic fixture choice also supports PCM5102A, whose nominal 2.1 V RMS
full-scale output exceeds UCA222's specified +2 dBV maximum input. It does not
establish that this UDA1334 connection clips. The UDA1334ATS datasheet specifies
typical 0.9 V RMS full-scale output at 3.0 V analog supply, proportional to supply.
At 3.3 V the nominal value is 0.99 V RMS, below approximately 1.26 V RMS input
maximum. Neither typical output nor nominal supply is a measured worst-case bound.

UCA222 capture has fixed input sensitivity. Its headphone knob and ALSA playback
controls cannot establish recording gain, input headroom or AGC state.

## Options considered

- Keep the physical pad as a universal prerequisite: preserves the approved
  fixture design and extra headroom, but requires absent hardware and additional
  component/mismatch characterization for a nominally compatible DAC.
- Accept nominal direct compatibility: avoids the pad, but confuses datasheet
  typical values with measured qualification. Rejected as an acceptance shortcut.
- Review a DAC-specific measured direct-input contract: preserves qualification,
  uncertainty and defect sensitivity, while making attenuation conditional on
  the actual electrical and capture envelope rather than DAC family assumptions.

## Decision and rationale

Propose the third option for this declared UDA1334 fixture only. Qualification
must record the actual DAC/breakout/supply evidence, return path, common ground,
direct ALSA identity, fixed-input policy and measurement envelope. Unknown supply,
coupling or safe load state must remain unknown and hold the corresponding gate.

Use independent, known digital excitation and staged levels to characterize
channel mapping, gain, offset/noise, linearity and clipping/headroom. Include the
intended maximum output envelope before claiming full-envelope qualification.
A quiet successful tone cannot qualify full-scale capture. Do not lower supported
product volume or omit high-level cases merely to obtain a fixture pass.

Absolute voltage/headroom evidence needs an independent measurement/reference
boundary. The same uncalibrated DAC-to-ADC loop cannot independently establish its
own analog ceiling or locate clipping. Load review must include the datasheet's
minimum 3 kOhm load and its series-resistance requirement above 50 pF capacitive
loading, not merely the UCA222 nominal input resistance.

Obtain human approval of source-specific numeric checks and their uncertainty before candidate
acceptance. Retain independent defect controls and two clean 130-second captures.
Any xrun, short capture, USB reset, kernel/capture warning, format drift or repaired
WAV fails the applicable capture boundary. If direct input cannot meet the reviewed
envelope, require a measured pad or different capture interface; do not relax limits.

The detailed proposed contract lives in
[direct-input qualification](../testing/uca222-direct-input-qualification.md).
The existing SA0 pad requirement remains approved until explicit owner approval
of its replacement. Preparation is not electrical qualification or PB-025 Ready.

## Consequences

This proposal is fixture-specific, not a blanket waiver for UDA1334 clones or
PCM5102A. It adds real measurement and uncertainty work, preserves fixed-input
identity, and keeps ADC samples distinct from I2S words and presentation time.
No analog pass establishes exact LC3 decode, RF delivery, physical FLPR/IPC,
Bluetooth conformance, calibrated fidelity or release acceptance.

## References

- PB-025 and PB-026; [System HIL plan](../development/system-hil-milestones.md),
  "Future stereo capture" and SA0/SA1.
- [Independent audio validation plan](../development/independent-audio-validation-plan.md).
- [UDA1334ATS datasheet](https://cdn-shop.adafruit.com/product-files/3678/UDA1334ATS.pdf),
  analog characteristics and supply-dependent output level.
- [UCA222 manual](https://www.parts-express.com/pedocs/manuals/248-6504-behringer-uca222-manual-43257.pdf),
  recording input specification and separate headphone controls.
