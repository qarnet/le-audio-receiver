/* SPDX-License-Identifier: Apache-2.0 */
#include "audio_sdu_trace.h"
#include <errno.h>
#include <string.h>
#include <zephyr/kernel.h>
#if defined(CONFIG_USE_SEGGER_RTT) && !defined(CONFIG_ZTEST)
#include <SEGGER_RTT.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>
#define SDU_TRACE_STREAMING 1
#endif

static struct k_spinlock lock;
static struct audio_sdu_trace_status status;
#if !defined(SDU_TRACE_STREAMING)
static struct audio_sdu_trace_record records[AUDIO_SDU_TRACE_RECORDS];
static uint8_t payload[AUDIO_SDU_TRACE_BYTES];
#endif
static int64_t expires;
static char previous_nonce[33];

static bool nonce_valid(const char *nonce)
{
	if (!nonce) {
		return false;
	}
	for (size_t i = 0; i < 32U; i++) {
		if (!((nonce[i] >= '0' && nonce[i] <= '9') ||
		      (nonce[i] >= 'a' && nonce[i] <= 'f'))) {
			return false;
		}
	}
	return nonce[32] == '\0';
}

int audio_sdu_trace_arm(const char *nonce)
{
	if (!nonce_valid(nonce)) {
		return -EINVAL;
	}
	k_spinlock_key_t key = k_spin_lock(&lock);
	if (!strcmp(nonce, previous_nonce)) {
		k_spin_unlock(&lock, key);
		return -EALREADY;
	}
	if (status.active || status.nonce[0]) {
		k_spin_unlock(&lock, key);
		return -EBUSY; /* Never implicitly overwrite an unread episode. */
	}
	uint32_t generation = status.generation + 1U;
	memset(&status, 0, sizeof(status));
	memcpy(status.nonce, nonce, 33U);
	memcpy(previous_nonce, nonce, 33U);
	status.generation = generation;
	status.active = true;
	expires = k_uptime_get() + 90000;
#if defined(SDU_TRACE_STREAMING)
	SEGGER_RTT_Init();
	SEGGER_RTT_SetFlagsUpBuffer(0, SEGGER_RTT_MODE_NO_BLOCK_SKIP);
	uint8_t begin[36];
	memcpy(begin, "LCAR", 4);
	memcpy(begin + 4, nonce, 32);
	if (SEGGER_RTT_WriteNoLock(0, begin, sizeof(begin)) != sizeof(begin)) {
		status.dropped++;
	}
#endif
	k_spin_unlock(&lock, key);
	return 0;
}

int audio_sdu_trace_seal(const char *nonce)
{
	if (!nonce_valid(nonce)) {
		return -EINVAL;
	}
	k_spinlock_key_t key = k_spin_lock(&lock);
	int result = strcmp(nonce, status.nonce) ? -ESTALE : 0;
	if (!result) {
		if (status.active && k_uptime_get() >= expires) {
			status.expired = true;
		}
		status.active = false;
	}
	k_spin_unlock(&lock, key);
	return result;
}

int audio_sdu_trace_clear(const char *nonce)
{
	if (!nonce_valid(nonce)) {
		return -EINVAL;
	}
	k_spinlock_key_t key = k_spin_lock(&lock);
	int result = strcmp(nonce, status.nonce) ? -ESTALE : status.active ? -EBUSY : 0;
	if (!result) {
		status.nonce[0] = '\0';
		status.count = 0;
		status.bytes = 0;
	}
	k_spin_unlock(&lock, key);
	return result;
}

struct audio_sdu_trace_status audio_sdu_trace_status(void)
{
	k_spinlock_key_t key = k_spin_lock(&lock);
	if (status.active && k_uptime_get() >= expires) {
		status.active = false;
		status.expired = true;
	}
	struct audio_sdu_trace_status result = status;
	k_spin_unlock(&lock, key);
	return result;
}

void audio_sdu_trace_record(size_t slot, bool valid, bool has_ts, uint32_t timestamp,
			    uint16_t sequence, const uint8_t *data, size_t length,
			    uint32_t generation)
{
	k_spinlock_key_t key = k_spin_lock(&lock);
	if (!status.active || generation != status.generation) {
		k_spin_unlock(&lock, key);
		return;
	}
	if (k_uptime_get() >= expires) {
		status.active = false;
		status.expired = true;
	} else if (slot > 1 || length > AUDIO_SDU_TRACE_MAX_SDU || (length && !data)) {
		status.oversize++;
	} else if (status.count >= AUDIO_SDU_TRACE_RECORDS ||
		   length > AUDIO_SDU_TRACE_BYTES - status.bytes) {
		status.dropped++;
	} else {
#if defined(SDU_TRACE_STREAMING)
		uint8_t packet[24 + AUDIO_SDU_TRACE_MAX_SDU];
		memcpy(packet, "LCR1", 4);
		sys_put_le32(status.count, packet + 4);
		sys_put_le32(timestamp, packet + 8);
		sys_put_le16(sequence, packet + 12);
		sys_put_le16(length, packet + 14);
		sys_put_le16(slot, packet + 16);
		sys_put_le16((valid ? 1U : 0U) | (has_ts ? 2U : 0U), packet + 18);
		uint32_t crc = crc32_ieee(packet + 4, 16);
		crc = crc32_ieee_update(crc, data, length);
		sys_put_le32(crc, packet + 20);
		if (length) {
			memcpy(packet + 24, data, length);
		}
		if (SEGGER_RTT_WriteNoLock(0, packet, 24 + length) != 24 + length) {
			status.dropped++;
		} else {
			status.count++;
			status.bytes += length;
		}
#else
		struct audio_sdu_trace_record *record = &records[status.count++];
		*record = (struct audio_sdu_trace_record){
			.slot = slot,
			.flags = (valid ? 1U : 0U) | (has_ts ? 2U : 0U),
			.sequence = sequence,
			.timestamp = timestamp,
			.length = length,
			.offset = status.bytes,
		};
		if (length) {
			memcpy(payload + status.bytes, data, length);
		}
		status.bytes += length;
#endif
	}
	k_spin_unlock(&lock, key);
}

int audio_sdu_trace_get(const char *nonce, size_t index, struct audio_sdu_trace_record *record,
			uint8_t *data, size_t capacity)
{
	if (!nonce_valid(nonce) || !record || !data) {
		return -EINVAL;
	}
#if defined(SDU_TRACE_STREAMING)
	(void)index;
	(void)capacity;
	return -ENOTSUP; /* Raw rows are retained by the external RTT owner. */
#else
	k_spinlock_key_t key = k_spin_lock(&lock);
	int result = strcmp(nonce, status.nonce)        ? -ESTALE
		     : status.active                    ? -EBUSY
		     : index >= status.count            ? -ENOENT
		     : records[index].length > capacity ? -ENOSPC
							: 0;
	if (!result) {
		*record = records[index];
		memcpy(data, payload + record->offset, record->length);
	}
	k_spin_unlock(&lock, key);
	return result;
#endif
}
