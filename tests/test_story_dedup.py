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
            "title": (
                "\u54c8\u533b\u5927\u4e00\u9662\u4e3e\u529e\u4e16\u754c\u5fc3"
                "\u810f\u65e5\u591a\u5b66\u79d1\u8054\u5408\u4e49\u8bca - hlj"
                ".chinanews.com.cn"
            ),
            "source": "\u4e2d\u65b0\u7f51\u9ed1\u9f99\u6c5f",
        },
        {
            "title": (
                "\u54c8\u533b\u5927\u4e00\u9662\u795e\u7ecf\u5185\u79d1\u4e13\u5bb6\u5efa\u8bae\u8282\u5047\u65e5\u8fdc\u79bb\u7f3a\u8840\u6027\u5352\u4e2d"
                " - hlj.chinanews.com.cn"
            ),
            "source": "\u4e2d\u65b0\u7f51\u9ed1\u9f99\u6c5f",
        },
        {
            "title": (
                "\u54c8\u533b\u5927\u4e00\u9662\u9ad8\u8840\u538b\u4e13\u5bb6"
                "\u5efa\u8bae\u8c28\u9632\u8840\u538b\u6ce2\u52a8 - hlj.china"
                "news.com.cn"
            ),
            "source": "\u4e2d\u65b0\u7f51\u9ed1\u9f99\u6c5f",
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
        {
            "title": (
                "\u8840\u538b\u7ba1\u7406\u8981\u91cd\u89c6\u65e5\u5e38\u76d1"
                "\u6d4b - source.example.cn"
            ),
            "source": "\u7532\u62a5",
        },
        {
            "title": (
                "\u8840\u538b\u7ba1\u7406\u8981\u91cd\u89c6\u65e5\u5e38\u76d1"
                "\u6d4b - other.example.cn"
            ),
            "source": "\u4e59\u62a5",
        },
    ]

    assert len(pipeline._deduplicate_stories(articles)) == 1
