# Audio resource index

Generated from `source-index.json`; resource purposes are intended assertions, not passed test claims.

40 source stimuli; 36 mono encoder inputs. All are 48 kHz signed 16-bit PCM.

| Resource | Channels | Samples/channel | Reference input | License | Intended uses |
|---|---:|---:|---|---|---|
| [syn.silence_aligned](source/synthetic/wav/silence_aligned.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, silence_transition |
| [syn.silence_unaligned](source/synthetic/wav/silence_unaligned.wav) | 1 | 43217 | Mono | CC0-1.0 | codec_decode, silence_transition |
| [syn.tone_1000hz_1lsb](source/synthetic/wav/tone_1000hz_1lsb.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, low_level |
| [syn.tone_1000hz_2lsb](source/synthetic/wav/tone_1000hz_2lsb.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, low_level |
| [syn.tone_1000hz_16lsb](source/synthetic/wav/tone_1000hz_16lsb.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, low_level |
| [syn.tone_100hz](source/synthetic/wav/tone_100hz.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, analog_diagnostic |
| [syn.tone_1000hz](source/synthetic/wav/tone_1000hz.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, analog_diagnostic |
| [syn.tone_10000hz](source/synthetic/wav/tone_10000hz.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, analog_diagnostic |
| [syn.tone_18000hz](source/synthetic/wav/tone_18000hz.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, analog_diagnostic |
| [syn.multitone](source/synthetic/wav/multitone.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode |
| [syn.noise_fir](source/synthetic/wav/noise_fir.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode |
| [syn.noise_random_phase_bank](source/synthetic/wav/noise_random_phase_bank.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode |
| [syn.sweep_100_18000hz_unaligned](source/synthetic/wav/sweep_100_18000hz_unaligned.wav) | 1 | 43217 | Mono | CC0-1.0 | codec_decode |
| [syn.impulse_480samples_before](source/synthetic/wav/impulse_480samples_before.wav) | 1 | 5760 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_480samples_at](source/synthetic/wav/impulse_480samples_at.wav) | 1 | 5760 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_480samples_after](source/synthetic/wav/impulse_480samples_after.wav) | 1 | 5760 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_480samples_middle](source/synthetic/wav/impulse_480samples_middle.wav) | 1 | 5760 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_360samples_before](source/synthetic/wav/impulse_360samples_before.wav) | 1 | 4320 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_360samples_at](source/synthetic/wav/impulse_360samples_at.wav) | 1 | 4320 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_360samples_after](source/synthetic/wav/impulse_360samples_after.wav) | 1 | 4320 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.impulse_360samples_middle](source/synthetic/wav/impulse_360samples_middle.wav) | 1 | 4320 | Mono | CC0-1.0 | codec_decode, transient_boundary, plc_stimulus |
| [syn.smooth_tone_burst](source/synthetic/wav/smooth_tone_burst.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, silence_transition, plc_stimulus |
| [syn.tone_gates_and_steps_unaligned](source/synthetic/wav/tone_gates_and_steps_unaligned.wav) | 1 | 43217 | Mono | CC0-1.0 | codec_decode, silence_transition, plc_stimulus |
| [syn.tone_triangular_envelope](source/synthetic/wav/tone_triangular_envelope.wav) | 1 | 43200 | Mono | CC0-1.0 | codec_decode, changing_envelope, plc_stimulus |
| [syn.stereo_channel_id_unaligned](source/synthetic/wav/stereo_channel_id_unaligned.wav) | 2 | 43217 | Routing/analog only | CC0-1.0 | codec_decode, channel_routing, stereo_assembly, analog_diagnostic |
| [syn.stereo_channel_id_left_mono](source/synthetic/wav/stereo_channel_id_left_mono.wav) | 1 | 43217 | Mono | CC0-1.0 | codec_decode, channel_routing, stereo_assembly |
| [syn.stereo_channel_id_right_mono](source/synthetic/wav/stereo_channel_id_right_mono.wav) | 1 | 43217 | Mono | CC0-1.0 | codec_decode, channel_routing, stereo_assembly |
| [real.applause.0](source/real_audio/prepared/applause/applause_native.ch0.wav) | 1 | 345600 | Mono | CC0-1.0 | codec_decode, representative_environment |
| [real.music.0](source/real_audio/prepared/music/music_native.ch0.wav) | 1 | 388800 | Mono | CC0-1.0 | codec_decode, representative_music |
| [real.music.1](source/real_audio/prepared/music/music_native.ch1.wav) | 1 | 388800 | Mono | CC0-1.0 | codec_decode, representative_music |
| [real.music.interleaved](source/real_audio/prepared/music/music_native.interleaved.wav) | 2 | 388800 | Routing/analog only | CC0-1.0 | codec_decode, representative_music, channel_routing |
| [real.piano.0](source/real_audio/prepared/piano/piano_native.ch0.wav) | 1 | 388800 | Mono | CC0-1.0 | codec_decode, representative_music |
| [real.piano.1](source/real_audio/prepared/piano/piano_native.ch1.wav) | 1 | 388800 | Mono | CC0-1.0 | codec_decode, representative_music |
| [real.piano.interleaved](source/real_audio/prepared/piano/piano_native.interleaved.wav) | 2 | 388800 | Routing/analog only | CC0-1.0 | codec_decode, representative_music, channel_routing |
| [real.rain.0](source/real_audio/prepared/rain/rain_native.ch0.wav) | 1 | 230400 | Mono | CC0-1.0 | codec_decode, representative_environment |
| [real.rain.1](source/real_audio/prepared/rain/rain_native.ch1.wav) | 1 | 230400 | Mono | CC0-1.0 | codec_decode, representative_environment |
| [real.rain.interleaved](source/real_audio/prepared/rain/rain_native.interleaved.wav) | 2 | 230400 | Routing/analog only | CC0-1.0 | codec_decode, representative_environment, channel_routing |
| [real.snare.0](source/real_audio/prepared/snare/snare_native.ch0.wav) | 1 | 38148 | Mono | CC0-1.0 | codec_decode, representative_music |
| [real.speech_female.0](source/real_audio/prepared/speech_female/p225_003_mic1.ch0.wav) | 1 | 375751 | Mono | CC-BY-4.0 | codec_decode, representative_speech |
| [real.speech_male.0](source/real_audio/prepared/speech_male/p226_003_mic1.ch0.wav) | 1 | 395982 | Mono | CC-BY-4.0 | codec_decode, representative_speech |

## What each use means

- **analog_diagnostic**: signal presence, level, polarity or spectrum with calibrated measurement. Limits: no bit-exact ADC/DAC waveform acceptance; no analog qualification from a short fixture.
- **changing_envelope**: amplitude/time continuity. Limits: not volume-law qualification.
- **channel_routing**: no swap, duplication or missing channel; explicit independent L/R state. Limits: mono reference executable cannot ingest interleaved stereo.
- **codec_decode**: same encoded frames versus independent decoded PCM; full-block sample count and declared state. Limits: not source-PCM equality; not complete conformance.
- **low_level**: quantization-floor signal handling; unexpected nonzero output. Limits: not calibrated analog noise.
- **plc_stimulus**: stimulus for separately declared loss schedules. Limits: no universal sample-exact PLC expectation; no loss events are encoded in source audio.
- **representative_environment**: broadband and repeated transient content. Limits: not a complete environmental corpus.
- **representative_music**: tonal attacks, decays and dense mixtures. Limits: not complete musical genre coverage.
- **representative_speech**: natural voiced/unvoiced content and silence boundaries. Limits: two utterances are not perceptual-quality coverage.
- **silence_transition**: onset/stop continuity; preserved silence intervals. Limits: not RF recovery.
- **stereo_assembly**: same per-channel frames in Mode A and Mode B packaging. Limits: fixtures do not prove physical per-stream delivery.
- **transient_boundary**: transient positions near declared frame boundaries; fixed delay and tail handling. Limits: input index alone does not identify encoder output frame.

## Stereo combinations

- **distinct_lr**: L=`syn.stereo_channel_id_left_mono`, R=`syn.stereo_channel_id_right_mono`. Uses: channel_routing, stereo_assembly.
- **left_only**: L=`syn.stereo_channel_id_left_mono`, R=`syn.silence_unaligned`. Uses: channel_routing.
- **right_only**: L=`syn.silence_unaligned`, R=`syn.stereo_channel_id_right_mono`. Uses: channel_routing.

These combinations support separate Mode A/Mode B packaging. They do not imply RF or hardware execution. Reference files and their measured delay/tail policy are indexed separately after verified generation. See [suite guide](README.md).
