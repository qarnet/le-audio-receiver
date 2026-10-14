/* SPDX-License-Identifier: Apache-2.0 */
/* Pipe boundary for the real decoder. No expected PCM or codec substitutes. */
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <zephyr/sys/printk.h>
#include <nsi_host_trampolines.h>
#include <nsi_main.h>
#include "audio_decode.h"
#include "audio_stream_session.h"
#include "audio_sink.h"
#include "audio_volume.h"
#include "audio_stats.h"

static struct audio_decode_ctx ctx;
static uint8_t payload[800];
static int16_t pcm[960];
static int output_fd;
static int trace_fd;
static uint32_t output_samples;
static uint32_t output_blocks;
static uint32_t current_event;
static uint32_t interval_samples;

static void fail(void)
{
	printk("LC3_ERROR event=%u blocks=%u samples=%u\n", current_event, output_blocks,
	       output_samples);
	nsi_exit(1);
}

static void transfer(int fd, void *data, size_t length, bool output)
{
	uint8_t *p = data;
	while (length) {
		long n = output ? nsi_host_write(fd, p, length) : nsi_host_read(fd, p, length);
		if (n <= 0 || (size_t)n > length) {
			fail();
		}
		p += n;
		length -= (size_t)n;
	}
}

static uint32_t le32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
	       ((uint32_t)p[3] << 24);
}

static void emit_pcm(const int16_t *data, size_t count)
{
	uint8_t bytes[1920];
	if (count != interval_samples || count > 960 || output_blocks != current_event) {
		fail();
	}
	for (size_t j = 0; j < count; j++) {
		bytes[2 * j] = (uint16_t)data[j] & 0xffU;
		bytes[2 * j + 1] = (uint16_t)data[j] >> 8;
	}
	transfer(output_fd, bytes, count * 2, true);
	uint8_t event[8];
	for (size_t j = 0; j < 4; j++) {
		event[j] = current_event >> (8U * j);
		event[j + 4] = count >> (8U * j);
	}
	transfer(trace_fd, event, sizeof(event), true);
	output_blocks++;
	output_samples += count;
}

/* Explicit pre-volume observation seam. The codec/session remain real;
 * volume/ASRC/DMA are outside this suite's numerical verdict. */
void audio_volume_apply(int16_t *data, size_t count)
{
	emit_pcm(data, count);
}
void audio_sink_set_input_frames(uint16_t frames)
{
	(void)frames;
}
int audio_sink_push(const int16_t *data, size_t count)
{
	return data && count && count <= 960 ? 0 : -EINVAL;
}

static void session_open(uint32_t frame_us, uint32_t channels, uint32_t octets, bool mode_a)
{
	struct audio_stream_codec_shape shape = {
		.freq_hz = 48000,
		.frame_dur_us = frame_us,
		.octets_per_frame = octets,
		.frame_blocks_per_sdu = 1,
		.chan_count = mode_a ? 1 : channels,
	};
	if (audio_stream_session_init() || audio_stream_session_config(0, &shape) ||
	    (mode_a && audio_stream_session_config(1, &shape)) || audio_stream_session_enable(0) ||
	    (mode_a && audio_stream_session_enable(1))) {
		fail();
	}
	audio_stream_session_start_clear();
	audio_stream_session_rx_open();
}

int main(void)
{
	uint8_t header[24];
	const char *fd_string = nsi_host_getenv("LC3_OUTPUT_FD");
	char *end;
	if (!fd_string) {
		fail();
	}
	long output = strtol(fd_string, &end, 10);
	if (*end || output < 3 || output > 1024) {
		fail();
	}
	output_fd = (int)output;
	fd_string = nsi_host_getenv("LC3_TRACE_FD");
	if (!fd_string) {
		fail();
	}
	long trace = strtol(fd_string, &end, 10);
	if (*end || trace < 3 || trace > 1024 || trace == output) {
		fail();
	}
	trace_fd = (int)trace;
	transfer(0, header, sizeof(header), false);
	uint32_t frame_us = le32(header + 4);
	uint32_t channels = le32(header + 8);
	uint32_t octets = le32(header + 12);
	uint32_t count = le32(header + 16);
	uint32_t control = le32(header + 20);
	if (memcmp(header, "LCD1", 4) || (channels != 1 && channels != 2) ||
	    (frame_us != 7500 && frame_us != 10000) ||
	    (octets != (frame_us == 7500 ? 90U : 120U)) || count == 0 || count > 10000 ||
	    control > 14 ||
	    ((control == 5 || control == 8 || control == 10 || control == 12 || control == 13) &&
	     channels != 2) ||
	    (control == 9 && channels != 1) || (control >= 6 && control <= 8 && count % 2U)) {
		fail();
	}
	/* A rejected configuration followed by a valid retry must be usable. */
	if (audio_decode_config(&ctx, channels, 44100, frame_us, 1) != -EINVAL ||
	    audio_decode_config(&ctx, channels, 48000, frame_us, 1)) {
		fail();
	}
	uint32_t samples = frame_us * 48000U / 1000000U;
	interval_samples = samples * 2U;
	bool mode_a = control == 5 || control == 8 || control == 10 || control == 12;
	bool use_session = control >= 3 && control != 11;
	if (use_session) {
		session_open(frame_us, channels, octets, mode_a);
	}
	for (uint32_t i = 0; i < count; i++) {
		current_event = i;
		transfer(0, payload, octets * channels, false);
		if (use_session) {
			bool reopened = control >= 6 && control <= 8 && i >= count / 2U;
			if (reopened && i == count / 2U) {
				audio_stream_session_rx_close();
				audio_stream_session_reset_all();
				session_open(frame_us, channels, octets, mode_a);
			}
			uint32_t event = reopened ? i - count / 2U : i;
			uint32_t ts = 100000U + event * frame_us;
			bool valid = !((control == 9 || control == 10 || control == 13) &&
				       i == count / 2U);
			bool right_valid = !(control == 12 && i == count / 2U);
			if (control == 14 && i == count / 2U &&
			    audio_stream_session_recv(0, true, true, ts, event, payload,
						      octets * channels - 1U)) {
				fail();
			}
			if (audio_stream_session_recv(0, valid, true, ts, event,
						      valid ? payload : NULL,
						      mode_a ? octets : octets * channels) ||
			    (mode_a && audio_stream_session_recv(
					       1, right_valid, true, ts, event,
					       right_valid ? payload + octets : NULL, octets))) {
				fail();
			}
			continue;
		}
		/* Control deliberately violates continuous history, not codec code. */
		if (control == 1 && audio_decode_config(&ctx, channels, 48000, frame_us, 1)) {
			fail();
		}
		if (audio_decode_sdu(&ctx, payload, 0, true, pcm) != -EINVAL) {
			fail();
		}
		if (control == 2) {
			/* Isolation only: direct library output versus the wrapper. */
			if (lc3_decode(ctx.decoder, payload, octets, LC3_PCM_FORMAT_S16, pcm,
				       channels)) {
				fail();
			}
			if (channels == 2) {
				if (lc3_decode(ctx.decoder_r, payload + octets, octets,
					       LC3_PCM_FORMAT_S16, pcm + 1, 2)) {
					fail();
				}
			} else {
				audio_decode_mono_to_stereo(pcm, pcm, samples);
			}
		} else if (audio_decode_sdu(&ctx, payload, octets * channels,
					    !(control == 11 && i == count / 2U), pcm)) {
			fail();
		}
		emit_pcm(pcm, samples * 2U);
	}
	uint8_t extra;
	if (nsi_host_read(0, &extra, 1) != 0) {
		fail();
	}
	if (output_samples != count * samples * 2U) {
		fail();
	}
	if ((control == 9 || control == 10 || control == 11 || control == 12 || control == 13) &&
	    audio_stats_get().plc_frames == 0) {
		fail();
	}
	if (use_session) {
		audio_stream_session_rx_close();
		/* Check closed admission while configured, before reset can mask it. */
		if (audio_stream_session_recv(0, true, true, 100000, 0, payload, octets) !=
		    -EINVAL) {
			fail();
		}
		audio_stream_session_reset_all();
		if (audio_stream_session_recv(0, true, true, 100000, 0, payload, octets) !=
		    -EINVAL) {
			fail();
		}
	}
	audio_decode_reset(&ctx);
	if (audio_decode_sdu(&ctx, payload, octets * channels, true, pcm) != -EINVAL) {
		fail();
	}
	struct audio_stats stats = audio_stats_get();
	printk("LC3_RESULT blocks=%u samples=%u total=%u plc=%u errors=%u\n", output_blocks,
	       output_samples, stats.total_frames, stats.plc_frames, stats.decode_errors);
	nsi_exit(0);
	return 0;
}
