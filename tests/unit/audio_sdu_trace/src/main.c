/* SPDX-License-Identifier: Apache-2.0 */
#include "audio_sdu_trace.h"
#include <errno.h>
#include <string.h>
#include <zephyr/ztest.h>

static const char *token[] = {
	"11111111111111111111111111111111", "22222222222222222222222222222222",
	"33333333333333333333333333333333", "44444444444444444444444444444444",
	"55555555555555555555555555555555", "66666666666666666666666666666666",
};
static uint8_t bytes[240];

ZTEST(sdu_trace, test_exact_payload_flags_and_exclusive_episode)
{
	zassert_equal(audio_sdu_trace_arm("bad"), -EINVAL);
	zassert_ok(audio_sdu_trace_arm(token[0]));
	struct audio_sdu_trace_status status = audio_sdu_trace_status();
	zassert_equal(audio_sdu_trace_arm(token[1]), -EBUSY);
	memset(bytes, 0x7d, sizeof(bytes));
	audio_sdu_trace_record(1, true, true, 0xfffffff0U, 65535, bytes, 180, status.generation);
	memset(bytes, 0, sizeof(bytes));
	struct audio_sdu_trace_record result;
	zassert_equal(audio_sdu_trace_get(token[0], 0, &result, bytes, sizeof(bytes)), -EBUSY);
	zassert_equal(audio_sdu_trace_seal(token[1]), -ESTALE);
	zassert_ok(audio_sdu_trace_seal(token[0]));
	zassert_ok(audio_sdu_trace_get(token[0], 0, &result, bytes, sizeof(bytes)));
	zassert_equal(result.slot, 1);
	zassert_equal(result.flags, 3);
	zassert_equal(result.sequence, 65535);
	zassert_equal(result.timestamp, 0xfffffff0U);
	zassert_equal(result.length, 180);
	for (size_t i = 0; i < 180; i++) {
		zassert_equal(bytes[i], 0x7d);
	}
	zassert_equal(audio_sdu_trace_get(token[1], 0, &result, bytes, sizeof(bytes)), -ESTALE);
	zassert_ok(audio_sdu_trace_clear(token[0]));
	zassert_equal(audio_sdu_trace_arm(token[0]), -EALREADY);
}

ZTEST(sdu_trace, test_empty_lost_and_stale_generation)
{
	zassert_ok(audio_sdu_trace_arm(token[1]));
	struct audio_sdu_trace_status old = audio_sdu_trace_status();
	zassert_ok(audio_sdu_trace_seal(token[1]));
	zassert_ok(audio_sdu_trace_clear(token[1]));
	zassert_ok(audio_sdu_trace_arm(token[2]));
	struct audio_sdu_trace_status current = audio_sdu_trace_status();
	audio_sdu_trace_record(0, true, true, 1, 1, bytes, 120, old.generation);
	zassert_equal(audio_sdu_trace_status().count, 0);
	audio_sdu_trace_record(0, false, false, 0, 2, NULL, 0, current.generation);
	zassert_ok(audio_sdu_trace_seal(token[2]));
	struct audio_sdu_trace_record result;
	zassert_ok(audio_sdu_trace_get(token[2], 0, &result, bytes, sizeof(bytes)));
	zassert_equal(result.flags, 0);
	zassert_equal(result.length, 0);
	zassert_ok(audio_sdu_trace_clear(token[2]));
}

ZTEST(sdu_trace, test_arena_and_record_limits_do_not_accept_partial_capture)
{
	zassert_ok(audio_sdu_trace_arm(token[3]));
	struct audio_sdu_trace_status status = audio_sdu_trace_status();
	for (size_t i = 0; i < 200; i++) {
		audio_sdu_trace_record(0, true, true, i, i, bytes, 240, status.generation);
	}
	status = audio_sdu_trace_status();
	zassert_equal(status.count, AUDIO_SDU_TRACE_BYTES / 240);
	zassert_equal(status.dropped, 200 - AUDIO_SDU_TRACE_BYTES / 240);
	zassert_ok(audio_sdu_trace_seal(token[3]));
	zassert_ok(audio_sdu_trace_clear(token[3]));
	zassert_ok(audio_sdu_trace_arm(token[4]));
	status = audio_sdu_trace_status();
	for (size_t i = 0; i < AUDIO_SDU_TRACE_RECORDS + 1; i++) {
		audio_sdu_trace_record(0, false, true, i, i, NULL, 0, status.generation);
	}
	status = audio_sdu_trace_status();
	zassert_equal(status.count, AUDIO_SDU_TRACE_RECORDS);
	zassert_equal(status.dropped, 1);
	zassert_equal(status.bytes, 0);
	zassert_ok(audio_sdu_trace_seal(token[4]));
	zassert_ok(audio_sdu_trace_clear(token[4]));
}

ZTEST(sdu_trace, test_timeout_and_unsupported_shapes_are_explicit)
{
	zassert_ok(audio_sdu_trace_arm(token[5]));
	struct audio_sdu_trace_status status = audio_sdu_trace_status();
	audio_sdu_trace_record(0, true, true, 0, 0, bytes, 241, status.generation);
	audio_sdu_trace_record(2, true, true, 0, 0, bytes, 120, status.generation);
	zassert_equal(audio_sdu_trace_status().oversize, 2);
	k_sleep(K_SECONDS(91));
	zassert_ok(audio_sdu_trace_seal(token[5]));
	status = audio_sdu_trace_status();
	zassert_true(status.expired);
	zassert_false(status.active);
	zassert_ok(audio_sdu_trace_clear(token[5]));
}
ZTEST(sdu_trace, test_invalid_query_and_clear_recovery)
{
	const char *nonce = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
	struct audio_sdu_trace_record record;
	zassert_equal(audio_sdu_trace_seal(NULL), -EINVAL);
	zassert_equal(audio_sdu_trace_clear("invalid"), -EINVAL);
	zassert_equal(audio_sdu_trace_get(NULL, 0, &record, bytes, sizeof(bytes)), -EINVAL);
	zassert_ok(audio_sdu_trace_arm(nonce));
	zassert_equal(audio_sdu_trace_clear(token[0]), -ESTALE);
	zassert_equal(audio_sdu_trace_clear(nonce), -EBUSY);
	audio_sdu_trace_record(0, true, true, 1, 1, bytes, 120,
			       audio_sdu_trace_status().generation);
	zassert_ok(audio_sdu_trace_seal(nonce));
	zassert_equal(audio_sdu_trace_get(nonce, 0, &record, bytes, 119), -ENOSPC);
	zassert_equal(audio_sdu_trace_get(nonce, 1, &record, bytes, sizeof(bytes)), -ENOENT);
	zassert_equal(audio_sdu_trace_get(nonce, 0, NULL, bytes, sizeof(bytes)), -EINVAL);
	zassert_ok(audio_sdu_trace_get(nonce, 0, &record, bytes, sizeof(bytes)));
	zassert_ok(audio_sdu_trace_clear(nonce));
}
ZTEST_SUITE(sdu_trace, NULL, NULL, NULL, NULL, NULL);
