"""Pure message formatting helpers for linux-wechat-notify."""

import html
import re


PLACEHOLDERS = {
    3: "[图片]",
    34: "[语音]",
    42: "[名片]",
    43: "[视频]",
    47: "[表情]",
    48: "[位置]",
    10000: "[系统消息]",
    10002: "[撤回了一条消息]",
}


def format_notification(record):
    """Return a desktop-notification title and body for a decoded message."""
    msg_type = record.get("type")
    conversation = record.get("sender") or record.get("talker") or "WeChat"
    content = record.get("content") or ""
    participant = None

    # Group messages encode the participant before the first newline.
    if conversation.endswith("@chatroom") and "\n" in content:
        prefix, remainder = content.split("\n", 1)
        if prefix.endswith(":") and len(prefix) < 160:
            participant = prefix[:-1]
            content = remainder

    if msg_type in PLACEHOLDERS:
        body = PLACEHOLDERS[msg_type]
    elif msg_type == 49:
        title_match = re.search(r"<title>(.*?)</title>", content, re.S)
        body = "[链接/文件]"
        if title_match:
            body += " " + html.unescape(title_match.group(1)).strip()
    elif content.lstrip().startswith(("<?xml", "<msg", "<appmsg")):
        body = "[消息类型 %s]" % msg_type
    else:
        body = content.strip() or "[空消息]"

    title = conversation
    if participant:
        title += " · " + participant
    return title[:180], body[:600]
