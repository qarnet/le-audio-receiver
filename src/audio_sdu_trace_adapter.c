/* SPDX-License-Identifier: Apache-2.0 */
#include "audio_sdu_trace.h"
#include <string.h>

int __real_audio_stream_session_recv(size_t slot, bool valid, bool has_ts, uint32_t ts,
				     uint16_t sequence, const uint8_t *data, size_t length);

int __wrap_audio_stream_session_recv(size_t slot, bool valid, bool has_ts, uint32_t ts,
				     uint16_t sequence, const uint8_t *data, size_t length)
{
	struct audio_sdu_trace_status status = audio_sdu_trace_status();
	uint8_t copy[AUDIO_SDU_TRACE_MAX_SDU];
	bool copied = status.active && length <= sizeof(copy) && (!length || data);
	if (copied && length) {
		memcpy(copy, data, length);
	}
	int result =
		__real_audio_stream_session_recv(slot, valid, has_ts, ts, sequence, data, length);
	if (!result && status.active) {
		audio_sdu_trace_record(slot, valid, has_ts, ts, sequence, copied ? copy : NULL,
				       length, status.generation);
	}
	return result;
}
