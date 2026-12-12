/* SPDX-License-Identifier: Apache-2.0 */
/* Private diagnostic FD, never an expected-output generator. */
#include <stdint.h>
#include <stdlib.h>
#include <zephyr/sys/printk.h>
#include <nsi_host_trampolines.h>
#include <nsi_main.h>
#include "mdct.h"
#include "tables.h"
#include "sns.h"

_Static_assert(sizeof(float) == 4, "Stage protocol requires binary32");
_Static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "Stage protocol requires little endian");

void __real_lc3_mdct_inverse(enum lc3_dt dt, enum lc3_srate sr, enum lc3_srate sr_src,
			     const float *x, float *d, float *y);
void __real_lc3_sns_synthesize(enum lc3_dt dt, enum lc3_srate sr, const lc3_sns_data_t *data,
			       const float *x, float *y);

static int stage_fd = -1;

static void transfer(int fd, const void *data, size_t bytes)
{
	const uint8_t *p = data;
	while (bytes) {
		long n = nsi_host_write(fd, p, bytes);
		if (n <= 0 || (size_t)n > bytes) {
			printk("LC3_ERROR synthesis stage write\n");
			nsi_exit(1);
		}
		p += n;
		bytes -= n;
	}
}

static int descriptor(enum lc3_dt dt, enum lc3_srate sr)
{
	if ((dt != LC3_DT_10M && dt != LC3_DT_7M5) || sr != LC3_SRATE_48K ||
	    lc3_num_bands[dt][sr] != 64) {
		printk("LC3_ERROR synthesis diagnostic requires 10ms or 7.5ms at 48kHz\n");
		nsi_exit(1);
	}
	if (stage_fd < 0) {
		const char *text = getenv("LC3_STAGE_FD");
		char *end;
		long value = text ? strtol(text, &end, 10) : -1;
		if (!text || *end || value < 3 || value > 1024) {
			printk("LC3_ERROR synthesis descriptor\n");
			nsi_exit(1);
		}
		stage_fd = (int)value;
		uint32_t n = lc3_ns(dt, sr);
		uint32_t delayed = lc3_nd(dt, sr);
		uint32_t header[] = {0x3249444dU, n, delayed, n + delayed}; /* MDI2 */
		transfer(stage_fd, header, sizeof(header));
		transfer(stage_fd, lc3_mdct_win[dt][sr], (n + delayed) * sizeof(float));
	}
	return stage_fd;
}

void __wrap_lc3_sns_synthesize(enum lc3_dt dt, enum lc3_srate sr, const lc3_sns_data_t *data,
			       const float *x, float *y)
{
	static uint32_t ordinal;
	int fd = descriptor(dt, sr);
	uint32_t row[] = {0x31524653U, ordinal++}; /* SFR1 */
	int32_t side[] = {data->lfcb,
			  data->hfcb,
			  data->shape,
			  data->gain,
			  data->idx_a,
			  data->ls_a,
			  data->shape == 0 ? data->idx_b : 0,
			  data->shape == 0 ? data->ls_b : 0};
	transfer(fd, row, sizeof(row));
	transfer(fd, side, sizeof(side));
	transfer(fd, lc3_sns_lfcb[data->lfcb], 8U * sizeof(float));
	transfer(fd, lc3_sns_hfcb[data->hfcb], 8U * sizeof(float));
	transfer(fd, &lc3_sns_vq_gains[data->shape].v[data->gain], sizeof(float));
	transfer(fd, lc3_band_lim[dt][sr], 65U * sizeof(int));
	transfer(fd, x, lc3_ne(dt, sr) * sizeof(float));
	__real_lc3_sns_synthesize(dt, sr, data, x, y);
	transfer(fd, y, lc3_ne(dt, sr) * sizeof(float));
}

void __wrap_lc3_mdct_inverse(enum lc3_dt dt, enum lc3_srate sr, enum lc3_srate sr_src,
			     const float *x, float *d, float *y)
{
	static uint32_t ordinal;
	if (sr_src != sr) {
		printk("LC3_ERROR synthesis diagnostic requires equal sample rates\n");
		nsi_exit(1);
	}
	int fd = descriptor(dt, sr);
	uint32_t row[] = {0x3152464dU, ordinal++}; /* MFR1 */
	transfer(fd, row, sizeof(row));
	transfer(fd, x, lc3_ns(dt, sr) * sizeof(float));
	transfer(fd, d, lc3_nd(dt, sr) * sizeof(float));
	__real_lc3_mdct_inverse(dt, sr, sr_src, x, d, y);
	transfer(fd, y, lc3_ns(dt, sr) * sizeof(float));
	transfer(fd, d, lc3_nd(dt, sr) * sizeof(float));
}
