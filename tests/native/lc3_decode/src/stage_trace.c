/* SPDX-License-Identifier: Apache-2.0 */
/* Diagnostic metadata only. Call the real TNS exactly once, unchanged. */
#include <zephyr/sys/printk.h>
#include "tns.h"

void __real_lc3_tns_synthesize(enum lc3_dt dt, enum lc3_bandwidth bw, const lc3_tns_data_t *data,
			       float *x);

void __wrap_lc3_tns_synthesize(enum lc3_dt dt, enum lc3_bandwidth bw, const lc3_tns_data_t *data,
			       float *x)
{
	static unsigned ordinal;
	printk("LC3_STAGE tns ordinal=%u dt=%d bw=%d filters=%d weighting=%d", ordinal++, dt, bw,
	       data->nfilters, data->lpc_weighting);
	for (int f = 0; f < data->nfilters; f++) {
		printk(" order%d=%d rc%d=", f, data->rc_order[f], f);
		for (int k = 0; k < data->rc_order[f]; k++) {
			printk("%s%d", k ? "," : "", data->rc[f][k]);
		}
	}
	printk("\n");
	__real_lc3_tns_synthesize(dt, bw, data, x);
}
