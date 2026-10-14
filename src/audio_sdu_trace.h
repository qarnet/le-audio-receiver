/* SPDX-License-Identifier: Apache-2.0 */
#ifndef AUDIO_SDU_TRACE_H
#define AUDIO_SDU_TRACE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define AUDIO_SDU_TRACE_RECORDS 512U
#define AUDIO_SDU_TRACE_BYTES   32768U
#define AUDIO_SDU_TRACE_MAX_SDU 240U
struct audio_sdu_trace_record {
	uint32_t timestamp;
	uint16_t sequence;
	uint16_t length;
	uint16_t offset;
	uint8_t slot;
	uint8_t flags; /* bit 0 valid, bit 1 timestamp available */
};
struct audio_sdu_trace_status {
	char nonce[33];
	uint32_t generation;
	uint32_t count;
	uint32_t bytes;
	uint32_t dropped;
	uint32_t oversize;
	bool active;
	bool expired;
};
int audio_sdu_trace_arm(const char *nonce);
int audio_sdu_trace_seal(const char *nonce);
int audio_sdu_trace_clear(const char *nonce);
struct audio_sdu_trace_status audio_sdu_trace_status(void);
int audio_sdu_trace_get(const char *nonce, size_t index, struct audio_sdu_trace_record *record,
			uint8_t *data, size_t capacity);
/* Capture a real admitted callback. No formatted logging in receive path. */
void audio_sdu_trace_record(size_t slot, bool valid, bool has_ts, uint32_t timestamp,
			    uint16_t sequence, const uint8_t *data, size_t length,
			    uint32_t generation);
#endif
