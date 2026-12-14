"""Offline checks for layout queue integrity and receipt preservation."""

import importlib.util
import pathlib
import tempfile
import unittest

MODULE = pathlib.Path(__file__).resolve().parents[1] / "scripts/health/layout_tools.py"
SPEC = importlib.util.spec_from_file_location("layout_tools", MODULE)
TOOLS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOLS)


def original(number):
    return f"https://mp.weixin.qq.com/s?__biz=example&mid={number}&idx=1&sn=example"


def record(number, **fields):
    return {
        "record_id": f"recExample{number}",
        "fields": {
            "\u6587\u672c": f"\u793a\u4f8b\u65b0\u95fb{number}",
            "\u6765\u6e90\u94fe\u63a5": original(number),
            "\u53d1\u5e03\u65e5\u671f": "2026-11-02",
            "\u5ba1\u6838\u72b6\u6001": "\u81ea\u52a8\u9009\u5165",
            **fields,
        },
    }


class LayoutToolsTests(unittest.TestCase):
    def test_publisher_readback_accepts_english_and_historical_hints(self):
        hint_field = "\u521d\u7b5b\u63d0\u793a"
        hints = [
            "Publisher: Example Publisher. Original reviewed in WeChat.",
            "\u516c\u4f17\u53f7\uff1aExample Publisher\u3002",
        ]
        for hint in hints:
            snapshot = {
                "daily": [record(1, **{hint_field: hint})],
                "reference": [],
            }
            output = TOOLS.prepare_queue(snapshot, "2026-11", 29)
            self.assertEqual(
                output["groups"][0]["articles"][0]["source"], "Example Publisher"
            )

    def test_original_identity_ignores_tracking_and_parameter_order(self):
        reordered = (
            "https://mp.weixin.qq.com/s?sn=example&idx=1&mid=1&__biz=example&scene=1"
        )
        self.assertEqual(TOOLS.original_key(original(1)), TOOLS.original_key(reordered))
        for invalid in [
            "http://mp.weixin.qq.com/s/example",
            "https://example.com/s/example",
            "https://mp.weixin.qq.com/s?mid=1",
            "https://mp.weixin.qq.com/s?__biz=x&mid=1&mid=2&idx=1&sn=x",
        ]:
            with self.assertRaises(ValueError):
                TOOLS.original_key(invalid)

    def test_queue_preserves_human_decisions_and_excludes_assigned_duplicates(self):
        snapshot = {
            "daily": [
                record(1),
                record(2),
                record(3),
                record(4),
                record(5),
                record(6, **{"\u5ba1\u6838\u72b6\u6001": "\u5f85\u5ba1"}),
                record(7, **{"\u53d1\u5e03\u65e5\u671f": "2026-11-31"}),
            ],
            "reference": [
                record(
                    90,
                    **{
                        "\u6765\u6e90\u94fe\u63a5": original(1),
                        "\u5c55\u793a\u671f\u53f7": "\u7b2c\u4e00\u671f",
                    },
                ),
                record(
                    91,
                    **{
                        "\u6765\u6e90\u94fe\u63a5": original(2),
                        "\u5ba1\u6838\u72b6\u6001": "\u6dd8\u6c70",
                    },
                ),
            ],
        }
        before = repr(snapshot)
        output = TOOLS.prepare_queue(snapshot, "2026-11", 29, ["recExample3"])
        self.assertEqual(
            [item["recordId"] for item in output["groups"][0]["articles"]],
            ["recExample4", "recExample5"],
        )
        self.assertFalse(output["groups"][0]["completeFive"])
        self.assertEqual(repr(snapshot), before)

    def test_queue_orders_earliest_first_and_never_presents_partial_group_as_complete(
        self,
    ):
        output = TOOLS.prepare_queue(
            {"daily": [record(i) for i in range(7)], "reference": []}, "2026-11", 29
        )
        self.assertEqual([group["number"] for group in output["groups"]], [29, 30])
        self.assertEqual(
            [group["completeFive"] for group in output["groups"]], [True, False]
        )

    def test_preflight_cannot_claim_cloud_acceptance(self):
        articles = [
            {
                "recordId": f"recExample{i}",
                "url": original(i),
                "source": "\u793a\u4f8b\u6765\u6e90",
                "date": "2026-11-02",
                "title": "\u793a\u4f8b\u6807\u9898",
                "topic": "\u793a\u4f8b\u6807\u7b7e",
                "summary": "\u793a\u4f8b\u6458\u8981",
                "takeaway": "\u793a\u4f8b\u542f\u793a",
                "imageUrl": "https://example.com/photo.png",
                "imageVerified": True,
            }
            for i in range(5)
        ]
        output = TOOLS.preflight({"number": 29, "articles": articles})
        self.assertTrue(output["textPreflightPassed"])
        self.assertFalse(output["checks"]["cloudSavedAndReadback"])
        self.assertFalse(output["checks"]["mobileVisualReview"])
        self.assertFalse(output["checks"]["feishuDisplayIssueSynced"])
        articles[4]["url"] = articles[0]["url"]
        self.assertFalse(TOOLS.preflight({"articles": articles})["textPreflightPassed"])

    def test_receipts_are_not_overwritten_and_paths_are_validated_before_fetch(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = pathlib.Path(directory) / "review.json"
            TOOLS.write_json(receipt, {"accepted": True})
            with self.assertRaises(FileExistsError):
                TOOLS.write_json(receipt, {"accepted": False})
            self.assertEqual(TOOLS.read_json(receipt), {"accepted": True})
            output = TOOLS.fetch_source(
                {"recordId": "../outside", "url": original(1)}, directory
            )
            self.assertEqual(output["status"], "invalid_record_or_original")


if __name__ == "__main__":
    unittest.main()
