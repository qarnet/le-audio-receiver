/* SPDX-License-Identifier: Apache-2.0 */
/* CPUAPP-only frozen-stream diagnostic. No Bluetooth, I2S or FLPR output. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/crc.h>
#include "audio_decode.h"
#include "audio_stats.h"

struct diagnostic_case {
	const char *source;
	const char *profile;
	uint32_t us;
	uint32_t samples;
	uint32_t octets;
	uint32_t count;
	const uint8_t *payload;
};
#include "diagnostic_cases.h"

static struct audio_decode_ctx ctx;
static int16_t pcm[960];
static char text[1921];
static uint8_t mono_bytes[960];
static const char hex[] = "0123456789abcdef";

int main(void)
{
	printk("LC3_START nonce=%s reference=%s\n", LC3_DIAG_NONCE, LC3_REFERENCE_INDEX_SHA256);
	for (size_t c = 0; c < ARRAY_SIZE(cases); c++) {
		const struct diagnostic_case *item = &cases[c];
		audio_stats_reset();
		if (audio_decode_config(&ctx, 1, 48000, item->us, 1)) {
			printk("LC3_TARGET_ERROR config case=%u\n", (unsigned)c);
			return 1;
		}
		printk("LC3_CASE source=%s profile=%s frames=%u samples=%u\n", item->source,
		       item->profile, item->count, item->samples);
		for (uint32_t i = 0; i < item->count; i++) {
			if (audio_decode_sdu(&ctx, item->payload + i * item->octets, item->octets,
					     true, pcm)) {
				printk("LC3_TARGET_ERROR decode frame=%u\n", i);
				return 1;
			}
			for (uint32_t j = 0; j < item->samples; j++) {
				if (pcm[j * 2] != pcm[j * 2 + 1]) {
					printk("LC3_TARGET_ERROR mono frame=%u sample=%u\n", i, j);
					return 1;
				}
				uint16_t sample = (uint16_t)pcm[j * 2];
				mono_bytes[j * 2] = sample & 0xffU;
				mono_bytes[j * 2 + 1] = sample >> 8;
				text[j * 4] = hex[(sample & 0xffU) >> 4];
				text[j * 4 + 1] = hex[sample & 0xfU];
				text[j * 4 + 2] = hex[sample >> 12];
				text[j * 4 + 3] = hex[(sample >> 8) & 0xfU];
			}
			text[item->samples * 4] = '\0';
			printk("LC3_PCM frame=%u crc=%08x %s\n", i,
			       crc32_ieee(mono_bytes, item->samples * 2U), text);
		}
		struct audio_stats stats = audio_stats_get();
		printk("LC3_CASE_END total=%u plc=%u errors=%u\n", stats.total_frames,
		       stats.plc_frames, stats.decode_errors);
		audio_decode_reset(&ctx);
	}
	printk("LC3_END nonce=%s cases=%u\n", LC3_DIAG_NONCE, (unsigned)ARRAY_SIZE(cases));
	return 0;
}
