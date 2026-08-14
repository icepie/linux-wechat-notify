#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WECHAT_PID="${WECHAT_PID:-}"

if [[ -z "$WECHAT_PID" ]]; then
  WECHAT_PID="$(pgrep -xo wechat || true)"
fi

if [[ -z "$WECHAT_PID" ]]; then
  printf '没有找到名为 wechat 的主进程，请先启动微信。\n' >&2
  exit 1
fi

if [[ ! -r "/proc/$WECHAT_PID/exe" ]]; then
  printf '微信进程 PID %s 不存在或无法访问。\n' "$WECHAT_PID" >&2
  exit 1
fi

printf '正在附加到微信 PID %s。按 Ctrl-C 后输入 detach 和 quit 可退出 GDB。\n' "$WECHAT_PID"
exec sudo -E /usr/bin/env WECHAT_NOTIFY_ROOT="$SCRIPT_DIR" gdb -q -p "$WECHAT_PID" \
  -ex "python import os, sys; sys.path.insert(0, os.environ['WECHAT_NOTIFY_ROOT'])" \
  -ex "source $SCRIPT_DIR/gdb_hook_wechat_messages.py" \
  -ex continue
