# UCA222 direct-input qualification proposal (PB-025)

**Proposed, not accepted or qualified.** Owner authorized review of a direct-input
contract for the declared UDA1334 fixture. See
[ADR 0006](../adr/0006-measured-direct-input-capture.md). This document does not
silently replace the approved SA0 physical pad requirement.

## Scope and non-scope

Qualify simultaneous stereo capture for the declared UDA1334 AUX-to-RCA return
path with no physical pad. Preserve two clean 130-second captures, frozen
source-specific checks, channel/defect sensitivity and explicit uncertainty.
Do not claim calibrated audio fidelity, infer DAC presence from I2S alone, apply
this contract to PCM5102A, or turn USB capture latency into presentation latency.

## Evidence gate before electrical excitation

Record actual DAC/breakout identity and how it was established, analog supply and
its evidence/uncertainty, output coupling, return-path connections and ground.
Separate owner declaration, datasheet bound and measurement. A digital-high rail
observation cannot establish supply voltage. Resolve unknowns needed for the
proposed excitation envelope instead of replacing them with assumed values.

UDA1334ATS specifies a minimum 3 kOhm output load. Its datasheet also requires
100 Ohm series resistance when capacitive loading exceeds 50 pF. Establish the
actual breakout output network, cable load and any parallel downstream equipment;
the UCA222's nominal 27 kOhm input does not resolve capacitive loading or unknown
parallel loads. Do not assume an Adafruit output circuit is present on a clone.

Use the declared safe analog load state. Full-level characterization requires
verified safe downstream load/disconnection or external mute; software mute cannot
simultaneously provide the intended analog excitation. Never disconnect DAC power
while the MCU drives I2S. No arbitrary GPIO excitation or supply-rail driving.

## Fixed recording input

Resolve one live USB/sound-card identity and use direct `hw:CARD,DEV` capture at
48,000 Hz, stereo S16_LE. Retain raw USB/udev, kernel/ALSA versions, hardware
parameters, mixer inventory and capture command/result. No PipeWire resampling,
automatic gain, format repair or recording gain inferred from playback controls.

The currently observed UCA222 has no ALSA recording gain/AGC control. The fixed-input
binding must represent that fact explicitly, not invent a capture mixer element
or use the physical headphone knob as recording gain. Recheck actual device state
before and after capture. Missing or contradictory identity/configuration fails.

## Measurement sequence and freeze

1. Establish silence/noise/offset and distinct-channel low-level response using
   independently known digital stimuli. Preserve the actual output/control history;
   source submission is not an output-word oracle.
2. Establish physical L/R mapping and cross-channel response. Record expected
   channel content independently rather than choosing the best permutation later.
   Retain polarity and frequency-response checks required by the existing A0 plan.
3. Increase declared levels within the reviewed electrical envelope. Measure gain
   linearity, waveform shape/distortion, peak distribution and clipping sensitivity.
   ADC non-rail samples alone cannot exclude analog clipping ahead of conversion.
4. Establish uncertainty from repeated measurements and the ADC/DAC clock mapping.
   Use one declared onset alignment and clock model, not per-window resynchronization
   or nonlinear warping that hides missing/repeated data.
5. Compare a conservative measured maximum-output envelope plus uncertainty with
   the observed usable capture envelope. Unknown margin means unqualified, not pass.
   Low-level-only measurements must be labeled as a limited diagnostic envelope.
6. Review and freeze numeric channel/level/noise/clipping/dropout/drift checks,
   calibration identities and analysis version before candidate acceptance.
   Human product-owner approval is required for this freeze and for replacement
   of the SA0 fixture contract. This proposal supplies no ungrounded universal threshold.
7. Execute two independent clean 130-second captures under the frozen contract.
   Preserve WAV bytes, intended output identities, capture diagnostics, results and
   immutable seals. Any missing evidence or resource failure prevents qualification.

Any attenuation needed by step 5 must be real, reviewed and measured, not inferred
from a quiet source or hidden by a lower product-volume limit. Direct-input
qualification either covers the reviewed output envelope or fails it.

## Owner-review measurement envelope

| Boundary | Required evidence | Acceptance hold |
| --- | --- | --- |
| DAC and return path | Actual breakout/coupling/output network, supply voltage and uncertainty, ground, resistive/capacitive load, cable and safe downstream state | Unknown electrical envelope or unsatisfied DAC load constraint |
| Excitation | Independent I2S words and actual volume/mute/control history; declared frequency/content/duration and supported maximum control state | Source bytes or requested controls substituted for actual output |
| Maximum waveform | RMS, peak, DC, crest factor, reconstruction peaks and transitions, all in their correct domains | Full-scale sine compatibility extrapolated to every supported waveform |
| Headroom method | Independent voltage/reference measurement with named instrument, method and uncertainty, plus ADC response/linearity characterization | Uncalibrated DAC-to-ADC loop treated as independent absolute-voltage proof |
| Relative capture response | Physical channel order/polarity, gain, frequency response, mismatch, cross-channel response, noise/offset and clock stability | Best-fit permutation/time warping hides faults; DAC/ADC clipping cause assigned without isolation |
| Freeze | Reviewed fixture-specific numeric limits and uncertainty, analysis/calibration identities, human approval and reconciled PB-025/A0/SA0 references | Proposed document or implementation mistaken for contract approval |
| Qualification | Two clean 130-second captures and independent defect controls under frozen contract | Quiet smoke, repaired capture or matrix pass substituted for fixture qualification |

The nominal 3.3 V DAC calculation provides about 2.09 dB of sine-level margin
against the UCA222 input specification, before tolerances and uncertainty. Both
are RMS figures: do not compare a DAC sine peak directly with an RMS input limit.
The UDA1334ATS typical 0.9 V RMS figure is specified at 1 kHz, 25 degrees C and
5 kOhm load; the table supplies no guaranteed maximum output. The UCA222 manual
does not supply a clipping-test tolerance for its maximum-input figure.

Record combined-loop response if no independent voltage reference is available,
but label absolute headroom and DAC-versus-ADC clipping attribution unavailable.
Such measurements do not satisfy the full electrical qualification gate.

## Defect sensitivity

Public capture/analysis tests must reject physical channel swap, one-channel loss,
duplication, wrong expected channel, leakage beyond the frozen bound, gain mismatch,
clipping, short/truncated WAV, repeated/missing intervals, clock drift beyond the
declared model, dropout and stale capture/calibration/session evidence.

Encoded file mutations establish analyzer sensitivity; fresh independent physical
captures establish fixture behavior. Neither substitutes for the other. Verify
valid retries after failed/cancelled captures, exclusive evidence roots, owned
process cleanup and unchanged prior artifacts. Do not repair a failed WAV or hide
an xrun merely to reach the expected sample count.

## Current unresolved gates

Actual breakout/supply/coupling/load evidence, measured maximum headroom, independent
output history, frozen uncertainty/numeric checks, defect sensitivity and two clean
130-second captures remain required. PB-025 backlog owns readiness and progress.
Nominal compatibility and earlier quiet-tone smoke close none of these gates.
