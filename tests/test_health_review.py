import json
from datetime import UTC, datetime, timedelta

from condenseit.config import HealthReviewConfig
from condenseit.pipeline.health_review import (
    generated_claim_issues,
    prior_digest_urls,
    review_health_candidates,
    select_recent_articles,
)


def _article(title: str, content: str, *, hours_ago: int = 2) -> dict[str, str]:
    return {
        "title": title,
        "content": content,
        "url": "https://news.example.cn/story",
        "published_at": (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat(),
    }


def test_unconfirmed_cause_of_death_is_held_as_a_lead() -> None:
    articles = [
        _article(
            "44\u5c81\u8f85\u8b66\u56e0\u516c\u6b89\u804c",
            "\u5f53\u5730\u516c\u5b89\u90e8\u95e8\u53d1\u5e03\u8ba3\u544a\u3002",
        ),
        _article(
            "49\u5c81\u6c11\u8b66\u5fc3\u6897\u53bb\u4e16",
            "\u5a92\u4f53\u79f0\u5176\u56e0\u6025\u6027\u5fc3\u808c\u6897\u6b7b\u79bb\u4e16\u3002",
        ),
        _article(
            "\u5eb7\u6865\u8fd0\u52a8\u5065\u5eb7\u5b63",
            "\u514d\u8d39\u666e\u62c9\u63d0\u8bfe\u7a0b\u3002",
        ),
        _article(
            "\u793e\u533a\u5065\u8eab\u6d3b\u52a8",
            "\u6d3b\u52a8\u4ecb\u7ecd\u987a\u5e26\u63d0\u5230\u5fc3\u810f\u5065\u5eb7\u3002",
        ),
        _article(
            "\u666e\u901a\u957f\u5bff\u4e60\u60ef",
            "\u6587\u7ae0\u8c08\u5230\u5fc3\u810f\u5065\u5eb7\u4e0e\u5fc3\u8840\u7ba1\u98ce\u9669\u3002",
        ),
        _article(
            "\u5e74\u5ea6\u5fc3\u8840\u7ba1\u6b7b\u4ea1\u7387\u62a5\u544a",
            "\u62a5\u544a\u53d1\u5e03\u4e86\u5fc3\u8840\u7ba1\u6b7b\u4ea1\u7387\u6570\u636e\u3002",
        ),
    ]

    ready, audit = review_health_candidates(
        articles,
        required_keywords=["\u5fc3\u8840\u7ba1", "\u5fc3\u6897", "\u5fc3\u810f"],
        title_keywords=["\u9ad8\u8840\u538b"],
        config=HealthReviewConfig(enabled=True),
    )

    assert [item["title"] for item in ready] == [
        "\u5e74\u5ea6\u5fc3\u8840\u7ba1\u6b7b\u4ea1\u7387\u62a5\u544a"
    ]
    assert [row["status"] for row in audit] == [
        "review",
        "review",
        "rejected",
        "rejected",
        "review",
        "ready",
    ]
    assert audit[0]["reason"] == "event_lead_without_confirmed_diagnosis"
    assert audit[1]["reason"] == "person_event_requires_source_and_cause_review"
    assert audit[4]["reason"] == "cardiovascular_terms_only_in_body"


def test_missing_date_does_not_auto_publish() -> None:
    article = _article(
        "\u5fc3\u8840\u7ba1\u75be\u75c5\u65b0\u62a5\u544a", "\u62a5\u544a\u5185\u5bb9"
    )
    article["published_at"] = ""

    ready, audit = review_health_candidates(
        [article],
        required_keywords=["\u5fc3\u8840\u7ba1"],
        title_keywords=[],
        config=HealthReviewConfig(enabled=True),
    )

    assert ready == []
    assert audit[0]["reason"] == "publication_date_unconfirmed"


def test_future_publication_date_is_held() -> None:
    article = _article(
        "\u5fc3\u8840\u7ba1\u5065\u5eb7\u62a5\u9053", "\u76f8\u5173\u5185\u5bb9"
    )
    article["published_at"] = (datetime.now(UTC) + timedelta(hours=3)).isoformat()

    ready, audit = review_health_candidates(
        [article],
        required_keywords=["\u5fc3\u8840\u7ba1"],
        title_keywords=[],
        config=HealthReviewConfig(enabled=True),
    )

    assert ready == []
    assert audit[0]["reason"] == "publication_date_in_future"


def test_previous_day_article_is_not_repackaged_as_today() -> None:
    now = datetime(2026, 10, 6, 0, tzinfo=UTC)
    url = "https://news.example.cn/story"
    digests = [
        {
            "created_at": "2026-10-04T00:00:00+00:00",
            "stats_json": json.dumps({"digest_items": [{"url": url}]}),
        },
        {
            "created_at": "2026-10-04T00:00:00+00:00",
            "stats_json": json.dumps(
                {"dry_run": True, "digest_items": [{"url": "https://preview.cn"}]}
            ),
        },
    ]
    used = prior_digest_urls(digests, timezone="Asia/Shanghai", now=now)
    article = _article(
        "\u5fc3\u8840\u7ba1\u5065\u5eb7\u62a5\u9053",
        "\u5fc3\u8840\u7ba1\u5065\u5eb7\u5185\u5bb9",
    )

    ready, audit = review_health_candidates(
        [article],
        required_keywords=["\u5fc3\u8840\u7ba1"],
        title_keywords=[],
        config=HealthReviewConfig(enabled=True),
        previously_used_urls=used,
    )

    assert used == {url}
    assert ready == []
    assert audit[0]["reason"] == "used_in_previous_digest"


def test_recent_selection_expands_from_24_to_48_hours() -> None:
    now = datetime(2026, 10, 6, 0, tzinfo=UTC)
    articles = [
        {
            "url": f"https://example.cn/{hours}",
            "published_at": (now - timedelta(hours=hours)).isoformat(),
        }
        for hours in (3, 30, 40, 65)
    ]

    selected = select_recent_articles(
        articles,
        HealthReviewConfig(enabled=True, target_articles=3),
        max_articles=5,
        now=now,
    )

    assert [item["url"] for item in selected] == [
        "https://example.cn/3",
        "https://example.cn/30",
        "https://example.cn/40",
    ]


def test_generated_claim_audit_flags_invented_diagnosis_age_and_cause() -> None:
    article = _article(
        "\u793e\u533a\u5065\u5eb7\u8bb2\u5ea7",
        "\u6587\u7ae0\u8ba8\u8bba\u8840\u538b\u548c\u8840\u8102\u7ba1\u7406\u3002",
    )
    issues = generated_claim_issues(
        article,
        {
            "hook_title": "42\u5c81\u7537\u5b50\u5fc3\u6897\u53bb\u4e16",
            "summary": "\u71ac\u591c\u5bfc\u81f4\u5fc3\u6897\u3002",
        },
    )

    assert "unsupported_claim:\u5fc3\u6897" in issues
    assert "unsupported_claim:\u53bb\u4e16" in issues
    assert "unsupported_age:42\u5c81" in issues
    assert "unsupported_causation" in issues


def test_contributor_short_text_and_alarmist_title_are_held() -> None:
    config = HealthReviewConfig(
        enabled=True,
        contributor_markers=[
            "\u672c\u6587\u4e3a\u6f8e\u6e43\u53f7\u4f5c\u8005\u6216\u673a\u6784"
        ],
        caution_title_phrases=["\u5f53\u5fc3"],
        minimum_source_text_chars=30,
    )
    articles = [
        _article(
            "\u5fc3\u6897\u4f4f\u9662\u6cbb\u7597\u8981\u5e26\u4ec0\u4e48",
            "\u672c\u6587\u4e3a\u6f8e\u6e43\u53f7\u4f5c\u8005\u6216\u673a\u6784\u5728\u5e73\u53f0\u53d1\u5e03\u3002",
        ),
        _article(
            "\u4e0d\u6ce8\u610f\u8fd9\u4e9b\u4e8b\uff0c\u5f53\u5fc3\u5fc3\u6897\u627e\u4e0a\u95e8",
            "\u6587\u7ae0\u6b63\u6587\u8be6\u7ec6\u8ba8\u8bba\u5fc3\u6897\u3002" * 4,
        ),
        _article("\u5fc3\u6897\u9884\u9632\u65b0\u63d0\u9192", "\u5f88\u77ed"),
    ]

    ready, audit = review_health_candidates(
        articles,
        required_keywords=["\u5fc3\u6897"],
        title_keywords=[],
        config=config,
    )

    assert ready == []
    assert [row["reason"] for row in audit] == [
        "contributor_content_requires_attribution_review",
        "sensational_headline_requires_review",
        "insufficient_original_article_text",
    ]


def test_substantive_contributor_article_can_pass_without_person_claims() -> None:
    article = _article(
        "\u5fc3\u8840\u7ba1\u5065\u5eb7\u7814\u7a76\u52a8\u6001",
        "\u7814\u7a76\u4ecb\u7ecd\u4e86\u8840\u538b\u7ba1\u7406\u4e0e\u5fc3\u8840\u7ba1\u98ce\u9669\u3002"
        * 12
        + (
            "\u672c\u6587\u4e3a\u6f8e\u6e43\u53f7\u4f5c\u8005\u6216\u673a"
            "\u6784\u5728\u5e73\u53f0\u53d1\u5e03\u3002"
        ),
    )

    ready, audit = review_health_candidates(
        [article],
        required_keywords=["\u5fc3\u8840\u7ba1"],
        title_keywords=[],
        config=HealthReviewConfig(
            enabled=True,
            contributor_markers=[
                "\u672c\u6587\u4e3a\u6f8e\u6e43\u53f7\u4f5c\u8005\u6216\u673a\u6784"
            ],
            minimum_source_text_chars=120,
        ),
    )

    assert ready == [article]
    assert audit[0]["status"] == "ready"


def test_garbled_source_text_is_held_for_review() -> None:
    ready, audit = review_health_candidates(
        [
            _article(
                "\u9ad8\u8840\u538b\u7ba1\u7406\u65b0\u63d0\u9192",
                "\ufffd" * 30 + "\u5fc3\u8840\u7ba1\u5065\u5eb7",
            )
        ],
        required_keywords=["\u5fc3\u8840\u7ba1"],
        title_keywords=["\u9ad8\u8840\u538b"],
        config=HealthReviewConfig(enabled=True),
    )

    assert ready == []
    assert audit[0]["reason"] == "corrupted_source_text"


def test_recent_selection_uses_seven_day_fallback_only_when_needed() -> None:
    now = datetime(2026, 10, 6, 0, tzinfo=UTC)
    articles = [
        {
            "url": f"https://example.cn/{hours}",
            "published_at": (now - timedelta(hours=hours)).isoformat(),
        }
        for hours in (12, 80, 130, 190)
    ]

    selected = select_recent_articles(
        articles,
        HealthReviewConfig(
            enabled=True,
            target_articles=3,
            selection_windows_hours=[24, 48, 72, 168],
        ),
        max_articles=5,
        now=now,
    )

    assert [item["url"] for item in selected] == [
        "https://example.cn/12",
        "https://example.cn/80",
        "https://example.cn/130",
    ]


def test_recent_selection_prefers_newer_reports_over_higher_ranked_old_ones() -> None:
    now = datetime(2026, 10, 6, 0, tzinfo=UTC)
    articles = [
        {
            "url": f"https://example.cn/{hours}",
            "published_at": (now - timedelta(hours=hours)).isoformat(),
        }
        for hours in (145, 44, 43, 140)
    ]

    selected = select_recent_articles(
        articles,
        HealthReviewConfig(
            enabled=True,
            target_articles=3,
            selection_windows_hours=[24, 48, 72, 168],
        ),
        max_articles=5,
        now=now,
    )

    assert [item["url"] for item in selected] == [
        "https://example.cn/43",
        "https://example.cn/44",
        "https://example.cn/140",
    ]
