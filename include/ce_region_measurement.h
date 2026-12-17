/* ce_region_measurement.h COPYRIGHT FUJITSU LIMITED 2026 */
/* SPDX-License-Identifier: Apache-2.0 */

#ifndef CE_REGION_MEASUREMENT_H
#define CE_REGION_MEASUREMENT_H

#ifdef __cplusplus
extern "C" {
#endif

void ce_perf_ctl_init(void);
void ce_perf_ctl_enable(void);
void ce_perf_ctl_disable(void);
void ce_perf_ctl_finalize(void);

#ifdef __cplusplus
}
#endif

#endif
