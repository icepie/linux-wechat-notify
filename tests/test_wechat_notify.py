import unittest

from wechat_notify import format_notification


class FormatNotificationTests(unittest.TestCase):
    def test_plain_direct_message(self):
        self.assertEqual(
            format_notification(
                {"type": 1, "sender": "wxid_alice", "content": " 你好 "}
            ),
            ("wxid_alice", "你好"),
        )

    def test_group_participant_prefix(self):
        self.assertEqual(
            format_notification(
                {
                    "type": 1,
                    "sender": "12345@chatroom",
                    "content": "wxid_bob:\n群消息",
                }
            ),
            ("12345@chatroom · wxid_bob", "群消息"),
        )

    def test_media_placeholder(self):
        self.assertEqual(
            format_notification(
                {"type": 3, "talker": "wxid_alice", "content": "<binary>"}
            ),
            ("wxid_alice", "[图片]"),
        )

    def test_link_title(self):
        self.assertEqual(
            format_notification(
                {
                    "type": 49,
                    "sender": "wxid_alice",
                    "content": "<appmsg><title>A &amp; B</title></appmsg>",
                }
            ),
            ("wxid_alice", "[链接/文件] A & B"),
        )

    def test_xml_is_not_shown_verbatim(self):
        self.assertEqual(
            format_notification(
                {"type": 77, "sender": "wxid_alice", "content": "<msg>raw</msg>"}
            ),
            ("wxid_alice", "[消息类型 77]"),
        )


if __name__ == "__main__":
    unittest.main()
