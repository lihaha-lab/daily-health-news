from condenseit.pipeline.orchestrator import _apply_publication_mode, _apply_topic_gate


def test_discovery_only_items_do_not_enter_digest() -> None:
    articles = [{"title": "Unverified public-figure report"}]

    assert _apply_publication_mode(articles, "discovery_only", "WeChat") == []


def test_direct_items_remain_eligible_for_digest() -> None:
    articles = [{"title": "Official health notice"}]

    assert _apply_publication_mode(articles, "direct", "Health agency") == articles


def test_topic_gate_rejects_generic_wellness_and_generated_health_angle() -> None:
    articles = [
        {
            "title": (
                "\u5eb7\u6865\u8fd0\u52a8\u5065\u5eb7\u5b63\u8ba9\u5065\u8eab"
                "\u670d\u52a1\u89e6\u624b\u53ef\u53ca"
            ),
            "content": (
                "\u514d\u8d39\u666e\u62c9\u63d0\u8bfe\u7a0b\u5e2e\u52a9\u5b66"
                "\u5458\u653e\u677e\u8eab\u4f53\u3001\u7f13\u89e3\u8d1f\u9762"
                "\u60c5\u7eea\u3002"
            ),
            "category": (
                "\u5fc3\u8111\u8840\u7ba1\u5065\u5eb7\u4e0e\u6c11\u751f\u65b0\u95fb"
            ),
            "summary": (
                "\u63d0\u9192\u5927\u5bb6\u5173\u6ce8\u5fc3\u8111\u8840\u7ba1"
                "\u5065\u5eb7\u3002"
            ),
        },
        {
            "title": "\u9ad8\u8840\u538b\u9632\u6cbb\u65b0\u6307\u5357",
            "content": "\u5173\u6ce8\u8840\u538b\u7ba1\u7406\u3002",
        },
        {
            "title": "\u793e\u533a\u6025\u6551\u57f9\u8bad",
            "description": (
                "\u6f14\u7ec3\u5fc3\u80ba\u590d\u82cf\u548cAED\u4f7f\u7528\u3002"
            ),
        },
        {
            "title": "\u6708\u997c\u600e\u4e48\u5403\u66f4\u5065\u5eb7",
            "content": (
                "\u9ad8\u8840\u538b\u4eba\u7fa4\u4e5f\u5e94\u6ce8\u610f\u996e"
                "\u98df\u3002"
            ),
        },
    ]

    accepted = _apply_topic_gate(
        articles,
        ["\u5fc3\u810f", "\u5fc3\u8840\u7ba1", "\u5fc3\u80ba\u590d\u82cf"],
        ["\u9ad8\u8840\u538b"],
    )

    assert [item["title"] for item in accepted] == [
        "\u9ad8\u8840\u538b\u9632\u6cbb\u65b0\u6307\u5357",
        "\u793e\u533a\u6025\u6551\u57f9\u8bad",
    ]


def test_topic_gate_is_optional_for_other_topic_packs() -> None:
    articles = [
        {"title": "\u4f53\u80b2\u65b0\u95fb", "content": "\u6bd4\u8d5b\u7ed3\u679c"}
    ]

    assert _apply_topic_gate(articles, [], []) == articles
