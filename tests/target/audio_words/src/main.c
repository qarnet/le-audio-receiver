/* SPDX-License-Identifier: Apache-2.0 */
/* Quiet direct-PCM CPUAPP diagnostic. No Bluetooth or offload selection. */
#include <errno.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/shell/shell.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include "audio_sink.h"
#include "audio_stats.h"
#include "audio_perf.h"
#include "word_vectors.h"

static K_SEM_DEFINE(start, 0, 1);
/* 0/2: waiting epoch 0/1; 1/3: its request owned; 4: done; 5: failed. */
static atomic_t state = ATOMIC_INIT(5);
static atomic_t cancelled;
static const int16_t silence[WORD_INPUT_FRAMES * 2U];

int32_t audio_drift_controller_update(int free_blocks)
{
	(void)free_blocks;
	return 0;
}
void audio_drift_reset(void)
{
}

static int go(const struct shell *shell, size_t argc, char **argv)
{
	(void)argc;
	atomic_val_t stage = atomic_get(&state);
	if (stage >= 4) {
		return -EALREADY;
	}
	if (stage & 1) {
		return -EBUSY;
	}
	unsigned epoch = stage / 2;
	const char *nonce = epoch ? WORD_NONCE_1 : WORD_NONCE_0;
	if (strcmp(argv[1], nonce)) {
		return -ESTALE;
	}
	if (!atomic_cas(&state, stage, stage + 1)) {
		return -EBUSY;
	}
	shell_print(shell, "WORD_ARM nonce=%s epoch=%u", nonce, epoch);
	k_sem_give(&start);
	return 0;
}

SHELL_CMD_ARG_REGISTER(word_go, NULL, "Run next finite quiet word epoch", go, 2, 0);

static int cancel(const struct shell *shell, size_t argc, char **argv)
{
	(void)argc;
	atomic_val_t stage = atomic_get(&state);
	if (stage != 1 && stage != 3) {
		return -ENOENT;
	}
	const char *nonce = stage == 3 ? WORD_NONCE_1 : WORD_NONCE_0;
	if (strcmp(argv[1], nonce)) {
		return -ESTALE;
	}
	atomic_set(&cancelled, 1);
	audio_sink_stream_close();
	shell_print(shell, "WORD_CANCEL nonce=%s", nonce);
	return 0;
}

SHELL_CMD_ARG_REGISTER(word_cancel, NULL, "Cancel owned quiet word epoch", cancel, 2, 0);

int main(void)
{
	int result = audio_sink_init();
	if (result) {
		printk("WORD_ERROR init=%d\n", result);
		return 1;
	}
	audio_sink_set_input_frames(WORD_INPUT_FRAMES);
	for (unsigned epoch = 0; epoch < 2U; epoch++) {
		const char *nonce = epoch ? WORD_NONCE_1 : WORD_NONCE_0;
		atomic_set(&state, epoch * 2U);
		printk("WORD_READY job=%s nonce=%s epoch=%u peak=%u\n", WORD_JOB_NONCE, nonce,
		       epoch, WORD_PEAK_LIMIT);
		k_sem_take(&start, K_FOREVER);
		audio_stats_reset();
		audio_perf_reset();
		result = audio_sink_stream_open();
		const int16_t (*input)[WORD_INPUT_FRAMES * 2U] =
			epoch ? word_input_1 : word_input_0;
		int64_t deadline = k_uptime_get() + 5000;
		unsigned submitted = 0;
		for (unsigned i = 0; !result && i < WORD_DATA_BLOCKS + WORD_TAIL_BLOCKS; i++) {
			if (atomic_get(&cancelled)) {
				result = -ECANCELED;
				break;
			}
			if (k_uptime_get() >= deadline) {
				result = -ETIMEDOUT;
				break;
			}
			result = audio_sink_push(i < WORD_DATA_BLOCKS ? input[i] : silence,
						 WORD_INPUT_FRAMES * 2U);
			if (!result) {
				submitted++;
			}
		}
		audio_sink_stop();
		struct audio_stats stats = audio_stats_get();
		struct audio_perf_path_snapshot paths[AUDIO_PERF_NUM_PATHS];
		struct audio_perf_queue_snapshot queue;
		audio_perf_snapshot(paths, &queue);
		printk("WORD_END nonce=%s epoch=%u status=%d submitted=%u underrun=%u resets=%u "
		       "repeats=%u writes_failed=%u push_failed=%u reason=%s\n",
		       nonce, epoch, result, submitted, stats.i2s_underruns, stats.stream_resets,
		       queue.repeat_fallback_count, queue.i2s_write_failures, queue.push_failures,
		       result == -ECANCELED ? "cancelled"
		       : result             ? "error"
					    : "complete");
		if (result || stats.i2s_underruns || stats.stream_resets ||
		    queue.repeat_fallback_count || queue.i2s_write_failures ||
		    queue.push_failures) {
			atomic_set(&state, 5);
			return 1;
		}
	}
	atomic_set(&state, 4);
	printk("WORD_COMPLETE job=%s\n", WORD_JOB_NONCE);
	return 0;
}
