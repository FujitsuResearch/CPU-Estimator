# Makefile COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

# --- ユーザー設定 (外部から上書き可能) ---
CC      ?= gcc
AR      ?= ar
ARFLAGS := rcs
# インストール先ディレクトリ (デフォルトは ~/local)
prefix  ?= $(HOME)/local

# --- ディレクトリ構成 ---
# プロジェクトルートからの相対パス
ROOT_DIR := .
INC_DIR  := $(ROOT_DIR)/include
SRC_DIR  := $(ROOT_DIR)/src

# ビルド出力先 (ソースディレクトリを汚さないための設定)
BUILD_DIR := $(ROOT_DIR)/build
OBJ_DIR   := $(BUILD_DIR)/obj
LIB_OUT_DIR := $(BUILD_DIR)/lib

# インストール先パス
INSTALL_LIB_DIR := $(prefix)/lib
INSTALL_INC_DIR := $(prefix)/include

# --- ターゲット設定 ---
TARGET_NAME := libce_region_measurement.a
TARGET      := $(LIB_OUT_DIR)/$(TARGET_NAME)

# ソースファイルの抽出
SRCS    := $(wildcard $(SRC_DIR)/*.c)
# オブジェクトファイルを build/obj 配下に配置するように変換
OBJS    := $(patsubst $(SRC_DIR)/%.c, $(OBJ_DIR)/%.o, $(SRCS))

# コンパイルオプション
CFLAGS  := -O2 -Wall -I$(INC_DIR)

# --- ターゲット定義 ---

.PHONY: all build install uninstall clean 

# 1. all: デフォルトでビルドを行う (インストールは含めない)
all: build

# 2. build: ビルドプロセスをまとめるターゲット
build: $(TARGET)
	@echo "Build completed: $(TARGET)"

# ライブラリの作成
$(TARGET): $(OBJS) | $(LIB_OUT_DIR)
	$(AR) $(ARFLAGS) $@ $^

# オブジェクトファイルの作成 (build/obj 配下に出力)
$(OBJ_DIR)/%.o: $(SRC_DIR)/%.c | $(OBJ_DIR)
	$(CC) $(CFLAGS) -c $< -o $@

# ディレクトリ作成 (Order-only prerequisite)
$(OBJ_DIR):
	mkdir -p $(OBJ_DIR)

$(LIB_OUT_DIR):
	mkdir -p $(LIB_OUT_DIR)

# 3. install: ビルド済みのファイルを prefix 配下に配置
install: build
	@echo "Installing to $(prefix)..."
	# ディレクトリの作成
	install -d $(INSTALL_LIB_DIR)
	install -d $(INSTALL_INC_DIR)
	# ライブラリファイルのコピー (権限 644)
	install -m 644 $(TARGET) $(INSTALL_LIB_DIR)
	# ヘッダーファイルなどincludeのコピー
	install -m 644 $(INC_DIR)/*.h $(INSTALL_INC_DIR)
	install -m 644 $(INC_DIR)/*.f90 $(INSTALL_INC_DIR)
	@echo "Installation completed."

# 4. uninstall: インストールしたファイルを削除
uninstall:
	@echo "Uninstalling from $(prefix)..."
	rm -f $(INSTALL_LIB_DIR)/$(TARGET_NAME)
	rm -f $(INSTALL_INC_DIR)/ce_region_measurement.h
	rm -f $(INSTALL_INC_DIR)/ce_region_measurement.f90
	@echo "Uninstallation completed."

# 5. clean: ビルド時の一時ファイルのみを削除
clean:
	rm -f $(OBJ_DIR)/*.o
	rm -f $(TARGET)

