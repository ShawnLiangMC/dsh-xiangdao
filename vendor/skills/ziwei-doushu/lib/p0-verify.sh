#!/bin/bash
# P0 验证入口：口径断言 + golden 基准生成与回归
cd "$(dirname "$0")/.." || exit 1
NODE="${NODE_BIN:-node}"
echo "=== 1. 生成基准 ==="
"$NODE" lib/manage-fixtures.js save
echo
echo "=== 2. 回归校验 ==="
"$NODE" lib/manage-fixtures.js verify