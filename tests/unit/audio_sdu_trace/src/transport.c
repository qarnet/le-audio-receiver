/* SPDX-License-Identifier: Apache-2.0 */
#include "audio_sdu_trace.h"
#include <errno.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/shell/shell.h>
#include <zephyr/shell/shell_dummy.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/ztest.h>

/* Controlled admission result isolates the adapter contract. Real receive,
 * codec and RF behavior remain covered by their separate integration lanes. */
static int admission;
static uint8_t received[240];
int __real_audio_stream_session_recv(size_t slot, bool valid, bool has_ts, uint32_t ts,
				     uint16_t sequence, const uint8_t *data, size_t length)
{
	ARG_UNUSED(slot);
	ARG_UNUSED(valid);
	ARG_UNUSED(has_ts);
	ARG_UNUSED(ts);
	ARG_UNUSED(sequence);
	if (length && data && length <= sizeof(received)) {
		memcpy(received, data, length);
	}
	return admission;
}
int __wrap_audio_stream_session_recv(size_t slot, bool valid, bool has_ts, uint32_t ts,
				     uint16_t sequence, const uint8_t *data, size_t length);

ZTEST(trace_transport, test_admitted_and_rejected_adapter_payloads)
{
	const char *nonce = "77777777777777777777777777777777";
	uint8_t data[] = {0x01, 0x23, 0x45, 0x67};
	memset(received, 0, sizeof(received));
	zassert_ok(audio_sdu_trace_arm(nonce));
	admission = -ESHUTDOWN;
	zassert_equal(__wrap_audio_stream_session_recv(1, true, true, 99, 42, data, sizeof(data)),
		      -ESHUTDOWN);
	zassert_mem_equal(received, data, sizeof(data));
	zassert_equal(audio_sdu_trace_status().count, 0);
	admission = 0;
	zassert_ok(__wrap_audio_stream_session_recv(1, true, true, 99, 43, data, sizeof(data)));
	memset(data, 0, sizeof(data));
	zassert_ok(audio_sdu_trace_seal(nonce));
	struct audio_sdu_trace_record record;
	zassert_ok(audio_sdu_trace_get(nonce, 0, &record, data, sizeof(data)));
	zassert_mem_equal(data, received, sizeof(data));
	zassert_equal(record.sequence, 43);
	zassert_equal(record.slot, 1);
	zassert_equal(record.flags, 3);
	zassert_ok(audio_sdu_trace_clear(nonce));
}

ZTEST(trace_transport, test_registered_shell_serializes_exact_record_and_retry)
{
	const struct shell *sh = shell_backend_dummy_get_ptr();
	WAIT_FOR(shell_ready(sh), 20000, k_msleep(1));
	zassert_true(shell_ready(sh));
	const char *nonce = "88888888888888888888888888888888";
	shell_backend_dummy_clear_output(sh);
	zassert_equal(shell_execute_cmd(sh, "lc3trace arm invalid"), -EINVAL);
	zassert_ok(shell_execute_cmd(sh, "lc3trace arm 88888888888888888888888888888888"));
	size_t size;
	const char *output = shell_backend_dummy_get_output(sh, &size);
	zassert_not_null(strstr(
		output,
		"LC3_RX_ARM nonce=88888888888888888888888888888888 records=512 bytes=32768"));
	uint8_t data[] = {0x12, 0xab};
	audio_sdu_trace_record(1, true, true, 123, 55, data, sizeof(data),
			       audio_sdu_trace_status().generation);
	zassert_equal(shell_execute_cmd(sh, "lc3trace dump 99999999999999999999999999999999"),
		      -ESTALE);
	shell_backend_dummy_clear_output(sh);
	zassert_ok(shell_execute_cmd(sh, "lc3trace dump 88888888888888888888888888888888"));
	output = shell_backend_dummy_get_output(sh, &size);
	uint8_t header[16];
	sys_put_le32(0, header);
	sys_put_le32(123, header + 4);
	sys_put_le16(55, header + 8);
	sys_put_le16(2, header + 10);
	sys_put_le16(1, header + 12);
	sys_put_le16(3, header + 14);
	uint32_t crc = crc32_ieee_update(crc32_ieee(header, sizeof(header)), data, sizeof(data));
	char expected[160];
	snprintk(expected, sizeof(expected),
		 "LC3_RX i=0 slot=1 seq=55 flags=3 ts=123 length=2 crc=%08x data=12ab", crc);
	zassert_not_null(strstr(output, expected));
	zassert_not_null(
		strstr(output, "LC3_RX_END nonce=88888888888888888888888888888888 count=1"));
	zassert_equal(size, strlen(output));
	zassert_ok(shell_execute_cmd(sh, "lc3trace clear 88888888888888888888888888888888"));
	zassert_equal(audio_sdu_trace_get(nonce, 0, &(struct audio_sdu_trace_record){0}, data,
					  sizeof(data)),
		      -ESTALE);
}
ZTEST_SUITE(trace_transport, NULL, NULL, NULL, NULL, NULL);
