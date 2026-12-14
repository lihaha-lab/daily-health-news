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
            "文本": f"示例新闻{number}",
            "来源链接": original(number),
            "发布日期": "2026-11-02",
            "审核状态": "自动选入",
            **fields,
        },
    }


class LayoutToolsTests(unittest.TestCase):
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
                record(6, **{"审核状态": "待审"}),
                record(7, **{"发布日期": "2026-11-31"}),
            ],
            "reference": [
                record(90, **{"来源链接": original(1), "展示期号": "第一期"}),
                record(91, **{"来源链接": original(2), "审核状态": "淘汰"}),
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
                "source": "示例来源",
                "date": "2026-11-02",
                "title": "示例标题",
                "topic": "示例标签",
                "summary": "示例摘要",
                "takeaway": "示例启示",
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
