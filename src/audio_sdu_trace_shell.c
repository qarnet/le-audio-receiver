/* SPDX-License-Identifier: Apache-2.0 */
#include "audio_sdu_trace.h"
#include <zephyr/shell/shell.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/byteorder.h>

static int arm(const struct shell *sh, size_t argc, char **argv)
{
	int result = audio_sdu_trace_arm(argv[1]);
	if (!result) {
		shell_print(sh, "LC3_RX_ARM nonce=%s records=%u bytes=%u", argv[1],
			    AUDIO_SDU_TRACE_RECORDS, AUDIO_SDU_TRACE_BYTES);
	}
	return result;
}
static int clear(const struct shell *sh, size_t argc, char **argv)
{
	return audio_sdu_trace_clear(argv[1]);
}
static int dump(const struct shell *sh, size_t argc, char **argv)
{
	int result = audio_sdu_trace_seal(argv[1]);
	if (result) {
		return result;
	}
	struct audio_sdu_trace_status status = audio_sdu_trace_status();
	shell_print(sh,
		    "LC3_RX_BEGIN version=1 nonce=%s count=%u bytes=%u dropped=%u oversize=%u "
		    "expired=%u",
		    status.nonce, status.count, status.bytes, status.dropped, status.oversize,
		    status.expired);
	uint8_t data[AUDIO_SDU_TRACE_MAX_SDU];
	char text[AUDIO_SDU_TRACE_MAX_SDU * 2U + 1U];
	const char *hex = "0123456789abcdef";
	for (size_t i = 0; i < status.count; i++) {
		struct audio_sdu_trace_record record;
		result = audio_sdu_trace_get(argv[1], i, &record, data, sizeof(data));
		if (result == -ENOTSUP) {
			break; /* Full raw records were streamed on dedicated RTT channel 0. */
		}
		if (result) {
			return result;
		}
		for (size_t j = 0; j < record.length; j++) {
			text[2U * j] = hex[data[j] >> 4];
			text[2U * j + 1U] = hex[data[j] & 15U];
		}
		text[2U * record.length] = '\0';
		uint8_t header[16];
		sys_put_le32(i, header);
		sys_put_le32(record.timestamp, header + 4);
		sys_put_le16(record.sequence, header + 8);
		sys_put_le16(record.length, header + 10);
		sys_put_le16(record.slot, header + 12);
		sys_put_le16(record.flags, header + 14);
		uint32_t crc = crc32_ieee(header, sizeof(header));
		crc = crc32_ieee_update(crc, data, record.length);
		shell_print(sh,
			    "LC3_RX i=%u slot=%u seq=%u flags=%u ts=%u length=%u crc=%08x data=%s",
			    (unsigned)i, record.slot, record.sequence, record.flags,
			    record.timestamp, record.length, crc, text);
	}
	shell_print(sh, "LC3_RX_END nonce=%s count=%u", status.nonce, status.count);
	return 0;
}
SHELL_STATIC_SUBCMD_SET_CREATE(
	lc3_rx_commands,
	SHELL_CMD_ARG(arm, NULL, "Arm bounded SDU observation with fresh nonce", arm, 2, 0),
	SHELL_CMD_ARG(dump, NULL, "Seal and dump matching episode", dump, 2, 0),
	SHELL_CMD_ARG(clear, NULL, "Clear sealed matching episode", clear, 2, 0),
	SHELL_SUBCMD_SET_END);
SHELL_CMD_REGISTER(lc3trace, &lc3_rx_commands, "Acceptance-only admitted SDU observation", NULL);
