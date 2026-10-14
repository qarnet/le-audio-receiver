/*
 * Copyright (c) 2025
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AUDIO_SINK_H
#define AUDIO_SINK_H

#include <stdint.h>
#include <stddef.h>

/**
 * @brief Initialize the audio sink backend.
 *
 * Configures the hardware output path (I2S, etc.) for 48 kHz, 16-bit,
 * stereo operation without starting DMA. The first admitted push primes
 * distinct silence buffers, queues its data block, and starts DMA.
 *
 * Idempotent: when the sink is already configured (possibly streaming),
 * an accidental repeated call returns 0 immediately without changing any
 * stream state (started, saved frame, input frame selection, ASRC/offload
 * state, slab ownership, I2S queue) and without issuing any trigger.
 * Initialization from unconfigured state performs the full normal init
 * exactly once; any first-attempt failure leaves the sink unconfigured
 * and a later retry is permitted.
 *
 * @retval 0 on success
 * @retval -ENODEV if output device not ready
 * @retval negative errno on other failures
 */
int audio_sink_init(void);

/**
 * @brief Push stereo interleaved PCM data to the audio sink.
 *
 * Data format: [L0, R0, L1, R1, ...] int16_t interleaved.
 * Expects exactly @p sample_count stereo samples (i.e. 2×n int16_t values).
 * Allocates from internal slab and queues via DMA.  Default/zero-timeout
 * behavior is non-blocking.  On nRF54L15, a started push may wait up to the
 * configured timeout while blocked on either a full I2S descriptor queue or a
 * released primary slab block.  Startup pre-fill and repeat fallback allocations
 * remain no-wait.
 *
 * @param stereo_data  Interleaved stereo PCM (int16_t, L/R/L/R/...).
 * @param sample_count Total int16_t values in buffer (must be even).
 *
 * @retval 0 on success
 * @retval -EIO if sink not initialized
 * @retval -EBUSY if sink is configured but push admission is closed
 * @retval -ENOMEM if no free slab block in no-wait paths
 *         (startup pre-fill, repeat fallback, or configured timeout disabled)
 * @retval -ENOMSG if the no-wait I2S descriptor queue is full.
 * @retval -EAGAIN if configured finite-timeout wait expires for a full
 *         descriptor queue or a post-START primary slab allocation.
 */
int audio_sink_push(const int16_t *stereo_data, size_t sample_count);

/**
 * @brief Stop audio sink output (DROP trigger, frees in-flight buffers).
 *
 * Closes push admission, waits until every already-admitted push fully
 * exits (including the emergency repeat fallback), then finalizes the
 * stop exactly once: resets timing/drift/actuator/rate-converter/ASRC
 * state and issues PREPARE-then-DROP when the DMA stream was started.
 * Overlapping stop callers share one finalization; every caller returns
 * only after the drain completes.
 *
 * `configured` stays true so reconnect works without re-calling
 * `audio_sink_init()`.  Sequential repeated stops rerun the software
 * resets but issue no extra I2S triggers.
 */
void audio_sink_stop(void);

/**
 * @brief Enable push admission for one stream session.
 *
 * Waits for any overlapping stop finalizer to complete, then enables
 * admission.  Does not reset or start DMA and does not alter saved
 * frame, frame duration, ASRC, rate, drift, or offload state.
 *
 * Idempotent while already open.  Only a valid BAP gate closed→open
 * transition may call this; a direct sink stop must not leave the BAP
 * gate open.
 *
 * @retval 0      admission enabled
 * @retval -EIO   sink is not configured
 */
int audio_sink_stream_open(void);

/**
 * @brief Atomically reject new pushes without waiting.
 *
 * Closes push admission; already-admitted pushes run to completion.
 * Safe from shell/BT thread context.  Idempotent.
 */
void audio_sink_stream_close(void);

/**
 * @brief Set the expected input stereo frames per push call.
 *
 * Called by the BAP codec configuration path so the sink can validate
 * against the negotiated frame duration (360 for 7.5 ms, 480 for 10 ms).
 * Must be called before the first push of a stream.
 *
 * Only 360 and 480 are supported.  Any other value (including 0) safely
 * resets to 480 so the identity path can never copy more than the fixed
 * 481-frame (1924-byte) slab block: 480 frames × 2 channels × 2 bytes
 * = 1920 bytes.
 */
void audio_sink_set_input_frames(uint16_t frames);

#endif /* AUDIO_SINK_H */
