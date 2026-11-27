from types import SimpleNamespace

from condenseit.pipeline.orchestrator import DigestPipeline, _story_title_tokens


def test_publisher_suffix_does_not_make_different_chinese_stories_duplicates() -> None:
    pipeline = DigestPipeline.__new__(DigestPipeline)
    pipeline.config = SimpleNamespace(
        relevance=SimpleNamespace(semantic_dedup_enabled=False)
    )
    pipeline._embed_provider = None
    articles = [
        {
            "title": "哈医大一院举办世界心脏日多学科联合义诊 - hlj.chinanews.com.cn",
            "source": "中新网黑龙江",
        },
        {
            "title": (
                "哈医大一院神经内科专家建议节假日远离缺血性卒中"
                " - hlj.chinanews.com.cn"
            ),
            "source": "中新网黑龙江",
        },
        {
            "title": "哈医大一院高血压专家建议谨防血压波动 - hlj.chinanews.com.cn",
            "source": "中新网黑龙江",
        },
    ]

    assert len(pipeline._deduplicate_stories(articles)) == 3
    assert "hlj" not in _story_title_tokens(articles[0]["title"])


def test_identical_headlines_from_different_publishers_are_deduplicated() -> None:
    pipeline = DigestPipeline.__new__(DigestPipeline)
    pipeline.config = SimpleNamespace(
        relevance=SimpleNamespace(semantic_dedup_enabled=False)
    )
    pipeline._embed_provider = None
    articles = [
        {"title": "血压管理要重视日常监测 - source.example.cn", "source": "甲报"},
        {"title": "血压管理要重视日常监测 - other.example.cn", "source": "乙报"},
    ]

    assert len(pipeline._deduplicate_stories(articles)) == 1
