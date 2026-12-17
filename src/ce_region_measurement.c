/* ce_region_measurement.c COPYRIGHT FUJITSU LIMITED 2026 */
/* SPDX-License-Identifier: Apache-2.0 */

#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <signal.h>

#include "ce_region_measurement.h"

/* -1:未初期化, 0:計測無効, 1:計測有効 */
static int ce_region_initialized = -1; 
static int ce_perf_ctl_fd = -1;

/* 環境変数の値をキャッシュする変数: -1:未判定, 0:FALSE, 1:TRUE */
static int cached_region_mode = -1;

/* 環境変数の値を判定し、結果をキャッシュして返す内部ヘルパー関数 */
static int get_region_mode(void) {
    if (cached_region_mode != -1) {
        return cached_region_mode;
    }
    const char *flag = getenv("CE_PERF_FLAG");
    if (flag != NULL && strcmp(flag, "FALSE") == 0) {
        cached_region_mode = 0;
        return cached_region_mode;
    } 

    const char *mode = getenv("CE_REGION_MODE");
    if (mode != NULL && strcmp(mode, "TRUE") == 0) {
        cached_region_mode = 1;
    } else {
        cached_region_mode = 0;
    }
    return cached_region_mode;
}

static ssize_t safe_write_ctl(int fd, const char *buf, size_t len)
{
    struct sigaction sa_ignore, sa_old;
    sa_ignore.sa_handler = SIG_IGN;
    sigemptyset(&sa_ignore.sa_mask);
    sa_ignore.sa_flags = 0;

    if (sigaction(SIGPIPE, &sa_ignore, &sa_old) == -1) {
        return write(fd, buf, len);
    }

    ssize_t n = write(fd, buf, len);
    int saved_errno = errno;
    sigaction(SIGPIPE, &sa_old, NULL);
    errno = saved_errno;
    return n;
}

void ce_perf_ctl_init(void)
{
    if (ce_region_initialized != -1) {
        return;
    }

    if (get_region_mode() == 1) {
        const char *ctl_file = getenv("CE_PERF_CTL_FILE");
        if (ctl_file == NULL) {
            fprintf(stderr,
                    "[ERROR] CE_PERF_CTL_FILE is not set. "
                    "Please set CE_PERF_CTL_FILE to the path of the control file before running this tool.\n");
            exit(1);
        }

        ce_perf_ctl_fd = open(ctl_file, O_WRONLY);
        if (ce_perf_ctl_fd == -1) {
            fprintf(stderr,
                    "[ERROR] Failed to open perf control file '%s': %s\n",
                    ctl_file, strerror(errno));
            exit(1);
        }
        ce_region_initialized = 1;
    } else {
        ce_region_initialized = 0;
    }
}

void ce_perf_ctl_enable(void)
{
    /* 1. モードがFALSEまたは未指定なら、何も処理しない */
    if (get_region_mode() == 0) {
        return;
    }

    /* 2. 区間指定 かつ initが呼ばれていない場合は異常終了 */
    if (ce_region_initialized == -1) {
        fprintf(stderr,
                "[ERROR] ce_perf_ctl_enable called before ce_perf_ctl_init.\n");
        exit(1);
    }

    /* 3. 正しく設定されている場合のみ書き込み */
    ssize_t n = safe_write_ctl(ce_perf_ctl_fd, "enable\n", 7);
    if (n != 7) {
        fprintf(stderr,
                "[ERROR] Failed to write \"enable\" to control file: %s\n", strerror(errno));
        exit(1);
    }
}

void ce_perf_ctl_disable(void)
{
    /* 1. モードがFALSEまたは未指定なら、何も処理しない */
    if (get_region_mode() == 0) {
        return;
    }

    /* 2. 区間指定 かつ initが呼ばれていない場合は異常終了 */
    if (ce_region_initialized == -1) {
        fprintf(stderr,
                "[ERROR] ce_perf_ctl_disable called before ce_perf_ctl_init.\n");
        exit(1);
    }

    /* 3. 正しく設定されている場合のみ書き込み */
    ssize_t n = safe_write_ctl(ce_perf_ctl_fd, "disable\n", 8);
    if (n != 8) {
        fprintf(stderr,
                "[ERROR] Failed to write \"disable\" to control file: %s\n", strerror(errno));
        exit(1);
    }
}

void ce_perf_ctl_finalize(void)
{
    if (ce_perf_ctl_fd != -1) {
        close(ce_perf_ctl_fd);
        ce_perf_ctl_fd = -1;
    }
    ce_region_initialized = -1;
}
