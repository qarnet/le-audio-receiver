/* SPDX-License-Identifier: Apache-2.0 */
#include <string.h>
#include <zephyr/ztest.h>
#include "audio_sink.h"
#include "audio_volume.h"
#include "audio_offload.h"
#include "fake_i2s.h"
#include "fake_vcp.h"
#include "word_vectors.h"

extern int peer_fault;
extern int32_t scripted_ppm;
void audio_i2s_test_reset_module_state(void);

static void wait_active(void)
{
	for (int i = 0; i < 2000 && !audio_offload_is_healthy(); i++) {
		k_sleep(K_MSEC(1));
	}
	zassert_true(audio_offload_is_healthy(), "Offload did not recover");
}

static void setup(void *unused)
{
	(void)unused;
	audio_offload_stream_stop();
	audio_sink_stop();
	fake_i2s_reset();
	audio_i2s_test_reset_module_state();
	fake_vcp_reset();
	peer_fault = 0;
	zassert_equal(audio_volume_init(), 0);
	zassert_equal(audio_sink_init(), 0);
	zassert_equal(audio_offload_init(), 0);
	audio_offload_stream_start();
	wait_active();
	zassert_equal(audio_sink_stream_open(), 0);
}

static void run_words(const struct word_block *blocks, bool fault)
{
	audio_sink_set_input_frames(blocks[0].frames);
	for (unsigned i = 0; i < WORD_BLOCKS; i++) {
		const struct word_block *b = &blocks[i];
		int16_t pcm[960];
		memcpy(pcm, b->input, b->frames * 4U);
		zassert_true(fake_vcp_emit_state(NULL, 0, b->volume, b->muted));
		audio_volume_apply(pcm, b->frames * 2U);
		if (i) {
			fake_i2s_release(fake_i2s_queued_ptr(0));
		}
		scripted_ppm = b->ppm;
		if (fault && i == 2) {
			peer_fault = 1;
		}
		if (fault && i == 4) {
			peer_fault = 2;
		}
		struct audio_offload_status before, after;
		audio_offload_get_status(&before);
		int start = fake_i2s_write_calls();
		zassert_equal(audio_sink_push(pcm, b->frames * 2U), 0);
		int finish = fake_i2s_write_calls();
		zassert_equal(finish - start, i ? 1 : 15);
		const struct fake_i2s_write_rec *record = fake_i2s_write_rec(finish - 1);
		zassert_true(fake_i2s_ptr_queued(record->ptr));
		zassert_equal(record->size, b->produced * 4U);
		const int16_t *actual = record->ptr;
		for (unsigned j = 0; j < b->produced * 2U; j++) {
			zassert_equal(actual[j], b->expected[j], "Block %u word %u", i, j);
		}
		audio_offload_get_status(&after);
		if (b->frames == 480) {
			if (fault && (i == 2 || i == 4)) {
				zassert_equal(after.success_count, before.success_count);
				zassert_equal(after.fallback_count, before.fallback_count + 1);
				wait_active();
			} else {
				zassert_equal(after.success_count, before.success_count + 1);
			}
		} else {
			zassert_equal(after.success_count, before.success_count);
		}
	}
	zassert_equal(fake_i2s_duplicate_write_violations(), 0);
	audio_sink_stop();
	audio_offload_stream_stop();
}

ZTEST(word_pipeline, test_480_volume_mute_and_fallback_words)
{
	run_words(w480, true);
}

ZTEST(word_pipeline, test_360_volume_mute_cpu_words)
{
	run_words(w360, false);
}

ZTEST(word_pipeline, test_stop_reopen_cold_word_history)
{
	run_words(w480, false);
	setup(NULL);
	run_words(w480, false);
}

ZTEST_SUITE(word_pipeline, NULL, NULL, setup, NULL, NULL);
