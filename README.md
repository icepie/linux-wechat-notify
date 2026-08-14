# linux-wechat-notify

通过 GDB 断点读取 Linux 微信收到的消息，并调用 `notify-send` 显示桌面通知。

当前版本根据 [Getting Linux WeChat Messages](https://aajax.top/2026/03/11/GettingLinuxWechatMessages/) 的思路实现。它不修改微信二进制，GDB 断点命中后会自动继续运行。

## 已验证环境

| 项目 | 值 |
| --- | --- |
| 微信可执行文件 | `/opt/wechat/wechat` |
| Build ID | `be2d6b53c50f5cf754b00a8001e5ee88980fdeeb` |
| 断点 RVA | `0x4a696ab` |
| 消息对象寄存器 | `$rsi` |

断点 RVA 和消息结构偏移与微信版本强相关。微信升级后必须重新定位，不能直接假设上表中的 RVA 仍然有效。

## 依赖

Debian/Ubuntu：

```bash
sudo apt install gdb procps libnotify-bin util-linux
```

## 使用

先启动并登录微信，然后运行：

```bash
./attach-wechat-gdb.sh
```

脚本会寻找主进程 `wechat`、附加 GDB、计算 ASLR 基址并设置断点。收到消息时，终端会输出一行 JSON，同时发送桌面通知。按 `Ctrl-C` 回到 GDB 后输入 `detach` 和 `quit` 可退出而不关闭微信。

可通过环境变量覆盖配置：

```bash
WECHAT_PID=12345 \
WECHAT_PATH_HINT=/opt/wechat/wechat \
WECHAT_BP_RVA=0x4a696ab \
WECHAT_MESSAGE_LOG="$HOME/.local/state/linux-wechat-notify/messages.jsonl" \
WECHAT_NOTIFY_ICON=wechat \
./attach-wechat-gdb.sh
```

`WECHAT_MESSAGE_LOG=off` 可以禁用落盘。默认日志位于微信进程所属用户的 `~/.local/state/linux-wechat-notify/messages.jsonl`。

## JSONL 格式

每一行是一个独立 JSON 对象，包含：

- `timestamp`：本地时区 ISO 8601 时间
- `type`：微信消息类型
- `svrid`：服务端消息 ID
- `sender` / `talker`：会话和参与者的原始标识
- `content`：解码后的原始消息内容
- `notify_title` / `notify_body`：通知中使用的标题和正文
- 若干 `0x...` 地址字段：用于定位版本变化后的结构偏移

图片、语音、视频、表情、位置、系统消息等会显示为可读占位符。群消息正文中的参与者前缀会被拆出并加入通知标题。

## 隐私

JSONL 日志包含真实联系人标识和聊天内容。分享日志或提交代码前应先检查文件；仓库的 `.gitignore` 默认排除所有 `*.jsonl` 和 `*.log`。不需要历史记录时建议使用 `WECHAT_MESSAGE_LOG=off`。

## 当前限制与后续计划

- 当前标题仍可能显示 `wxid_*` 或 `*@chatroom`，尚未解析真实联系人和群名称。
- 通知点击后激活或打开微信尚未实现。
- `wechat` 图标依赖系统现有图标主题，仓库尚未内置图标资源。
- 新微信版本需要重新分析断点 RVA 和消息结构。

## 测试

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile wechat_notify.py gdb_hook_wechat_messages.py
bash -n attach-wechat-gdb.sh
```

## License

[MIT](LICENSE)
