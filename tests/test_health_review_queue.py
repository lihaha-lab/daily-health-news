from datetime import UTC, datetime, timedelta

import pytest

from condenseit.config import AppConfig, WechatSourcesConfig
from condenseit.pipeline.orchestrator import _story_title_tokens
from condenseit.services.health_review_queue import (
    _deduplicate_candidates,
    _eligible,
    _existing_leads,
    _headline_key,
    _is_wechat_article,
    _publication_day,
    _review_feedback,
    _review_hint,
    _similar_story,
    _topic_score,
    run_review_queue,
)
from condenseit.store.database import ContentStore


def test_review_leads_require_specific_topic_original_url_and_recent_date():
    now = datetime.now(UTC)
    article = {
        "title": "\u5fc3\u6897\u6025\u6551\u65b0\u95fb",
        "url": "https://mp.weixin.qq.com/s/1",
        "published_at": (now - timedelta(days=70)).isoformat(),
    }
    assert _eligible(article, now, 90)
    assert not _eligible(
        {**article, "title": "\u5fc3\u7406\u5065\u5eb7\u6d3b\u52a8"}, now, 90
    )
    assert not _eligible({**article, "url": "http://mp.weixin.qq.com/s/1"}, now, 90)
    assert not _eligible(
        {**article, "published_at": (now - timedelta(days=91)).isoformat()}, now, 90
    )
    assert not _eligible(
        {
            **article,
            "title": (
                "\u4e16\u754c\u963f\u5c14\u8328\u6d77\u9ed8\u75c5\u65e5 - "
                "\u961c\u5916\u534e\u4e2d\u5fc3\u8840\u7ba1\u75c5\u533b\u9662"
            ),
        },
        now,
        90,
    )
    assert not _eligible(
        {**article, "title": "\u5fc3\u810f\u75c5\u4e49\u8bca\u6d3b\u52a8\u9884\u544a"},
        now,
        90,
    )


def test_review_prioritizes_heart_news_over_risk_factor_news():
    assert _topic_score({"title": "41\u5c81\u7a81\u53d1\u5fc3\u6897"}) > _topic_score(
        {"title": "\u5168\u56fd\u9ad8\u8840\u538b\u65e5\u5fc3\u8840\u7ba1\u79d1\u666e"}
    )
    assert (
        _topic_score(
            {
                "title": (
                    "\u5168\u56fd\u9ad8\u8840\u538b\u65e5\u5fc3\u8840\u7ba1\u79d1\u666e"
                )
            }
        )
        == 2
    )
    assert (
        _topic_score(
            {"title": "\u8dd1\u6b65\u540e\u7a81\u53d1\u9ad8\u8840\u538b\u6655\u5012"}
        )
        == 2
    )
    assert _is_wechat_article({"url": "https://mp.weixin.qq.com/s/abc"})
    assert not _is_wechat_article({"url": "https://www.thepaper.cn/a"})


@pytest.mark.parametrize(
    "title",
    [
        "42\u5c81\u7537\u5b50\u534a\u9a6c\u5b8c\u8d5b\u540e\u5012\u5730\u79bb\u4e16",
        "20\u591a\u5c81\u8dd1\u6b65\u7f51\u7ea2\u534a\u9a6c\u731d\u6b7b\uff0c\u8ddd\u79bb\u7ec8\u70b9\u4ec5500\u7c73\uff01",
        "\u8dd1\u8005\u6668\u8dd1\u65f6\u7a81\u7136\u660f\u5012\uff0c\u73b0\u573a\u6025\u6551\u540e\u9001\u533b",
        "\u7537\u5b50\u6253\u7bee\u7403\u540e\u7a81\u7136\u5012\u5730\uff0c\u62a2\u6551\u65e0\u6548",
    ],
)
def test_sports_acute_events_are_review_candidates(title):
    now = datetime.now(UTC)
    article = {
        "title": title,
        "url": "https://mp.weixin.qq.com/s/sports",
        "published_at": now.isoformat(),
    }
    assert _eligible(article, now, 90)
    assert _topic_score(article) > _topic_score(
        {"title": "\u9ad8\u8840\u538b\u65e5\u5e38\u7ba1\u7406"}
    )


@pytest.mark.parametrize(
    "title",
    [
        "\u534a\u9a6c\u62a5\u540d\u5f00\u59cb\uff0c\u5b8c\u8d5b\u5956\u724c\u53d1\u5e03",
        "\u8dd1\u6b65\u88c5\u5907\u6d4b\u8bc4\u4e0e\u8bad\u7ec3\u8425\u62db\u751f",
        "\u8fd0\u52a8\u660e\u661f\u56e0\u764c\u75c7\u79bb\u4e16",
        "\u8dd1\u53cb\u906d\u9047\u8f66\u7978\u62a2\u6551\u65e0\u6548\u79bb\u4e16",
        "\u6e38\u6cf3\u65f6\u6eba\u6c34\u8eab\u4ea1",
        "\u534a\u9a6c\u8fd0\u52a8\u5458\u56e0\u70ed\u5c04\u75c5\u7a81\u7136\u5012\u5730\u79bb\u4e16",
        "\u8dd1\u6b65\u6559\u7ec3\u7684\u7236\u4eb2\u79bb\u4e16",
        "42\u5c81\u7537\u5b50\u5012\u5730\u79bb\u4e16",
    ],
)
def test_sports_sources_do_not_make_unrelated_headlines_eligible(title):
    now = datetime.now(UTC)
    article = {
        "title": title,
        "url": "https://mp.weixin.qq.com/s/sports",
        "published_at": now.isoformat(),
    }
    assert not _eligible(article, now, 90)


def test_sports_review_hint_preserves_uncertain_cause_and_date_window():
    now = datetime.now(UTC)
    article = {
        "title": (
            "42\u5c81\u7537\u5b50\u534a\u9a6c\u5b8c\u8d5b\u540e\u5012\u5730\u79bb\u4e16"
        ),
        "url": "https://mp.weixin.qq.com/s/sports",
        "published_at": (now - timedelta(days=91)).isoformat(),
    }
    assert not _eligible(article, now, 90)
    assert (
        "cause unconfirmed; do not infer myocardial infarction or cardiac sudden death"
        in _review_hint(article)
    )
    assert _topic_score(article) < _topic_score(
        {"title": "\u8dd1\u6b65\u540e\u7a81\u53d1\u5fc3\u6897"}
    )
    assert (
        article["title"]
        == "42\u5c81\u7537\u5b50\u534a\u9a6c\u5b8c\u8d5b\u540e\u5012\u5730\u79bb\u4e16"
    )


def test_review_deduplicates_same_story_with_different_headline_wording():
    prior = [
        _story_title_tokens(
            "41\u5c81\u7b2c\u4e09\u6b21\u5fc3\u6897\uff0c\u8840\u7ba1\u600e\u4e48\u53d8\u8001\u7684"
        )
    ]
    assert _similar_story(
        (
            "41\u5c81\u7b2c3\u6b21\u5fc3\u6897\uff1a\u8840\u7ba1\u4e3a"
            "\u4f55\u53d8\u8001\uff1f - \u5730\u65b9\u62a5"
        ),
        prior,
    )
    assert not _similar_story(
        "\u5fc3\u6897\u540e\u5982\u4f55\u79d1\u5b66\u8fd0\u52a8", prior
    )


def test_same_event_anchors_deduplicate_short_and_long_rewrites():
    short = (
        "41\u5c81\u9ad8\u4e09\u73ed\u4e3b\u4efb\u7a81\u53d1\u5fc3"
        "\u6897\u79bb\u4e16,200\u591a\u540d\u5b66\u751f\u8d76\u6765"
        "\u9001\u522b"
    )
    long = (
        "41\u5c81\u4e2d\u5b66\u8001\u5e08\u5fc3\u6897\u79bb\u4e16,\u5e08\u6bcd\u4e00\u6761\u670b\u53cb\u5708\u5524\u56de200\u591a\u540d\u5b66\u751f\u6765\u9001\u522b:"
        "\u6709\u4eba\u4e0b\u73ed\u540e\u54ed\u7740\u5f00\u4e86\u8fd12\u5c0f\u65f6\u8f66\u524d\u6765,\u6709\u4eba\u4ece\u5916\u5730\u6253\u8f66\u8d76\u56de"
    )
    assert _similar_story(long, [_story_title_tokens(short)])
    assert _similar_story(short, [_story_title_tokens(long)])
    assert not _similar_story(
        "41\u5c81\u7537\u5b50\u5fc3\u6897\u540e\u7684\u8fd0\u52a8\u6307\u5357",
        [_story_title_tokens(short)],
    )


def test_publication_day_is_the_chinese_publishers_calendar_date():
    assert (
        _publication_day({"published_at": "2026-10-08T18:00:00+00:00"}) == "2026-10-09"
    )


def test_review_keeps_catalog_priority_version_of_same_story():
    articles = [
        {
            "title": (
                "41\u5c81\u7b2c\u4e09\u6b21\u5fc3\u6897\uff0c\u8840\u7ba1"
                "\u600e\u4e48\u53d8\u8001\u7684"
            ),
            "_source_priority": 1,
            "preference_score": 20,
        },
        {
            "title": (
                "41\u5c81\u7b2c3\u6b21\u5fc3\u6897\uff1a\u8840\u7ba1\u4e3a"
                "\u4f55\u53d8\u8001\uff1f"
            ),
            "_source_priority": 3,
            "preference_score": 1,
        },
    ]
    assert _deduplicate_candidates(articles) == [articles[1]]


def test_feedback_imports_only_explicit_labels():
    class Store:
        def has_article(self, url):
            return True

        def import_ratings_pairs(self, pairs):
            self.pairs = pairs
            return len(pairs)

    rows = [
        {
            "fields": {
                "\u91c7\u96c6\u65e5\u671f": "2026-10-10",
                "\u6765\u6e90\u94fe\u63a5": "https://a.cn/1",
                "\u5ba1\u6838\u72b6\u6001": "\u5165\u9009",
            }
        },
        {
            "fields": {
                "\u91c7\u96c6\u65e5\u671f": "2026-10-10",
                "\u6765\u6e90\u94fe\u63a5": "https://a.cn/2",
                "\u5ba1\u6838\u72b6\u6001": "\u6dd8\u6c70",
            }
        },
        {
            "fields": {
                "\u91c7\u96c6\u65e5\u671f": "2026-10-10",
                "\u6765\u6e90\u94fe\u63a5": "https://a.cn/3",
                "\u5ba1\u6838\u72b6\u6001": "\u5f85\u5ba1",
            }
        },
    ]
    store = Store()
    seen, learned = _review_feedback(rows, store)
    assert len(seen) == 3
    assert learned == 2
    assert store.pairs == [("https://a.cn/1", 5), ("https://a.cn/2", 1)]


def test_existing_leads_deduplicate_across_collection_days():
    rows = [
        {
            "fields": {
                "\u91c7\u96c6\u65e5\u671f": "2026-10-10",
                "\u6765\u6e90\u94fe\u63a5": "https://a.cn/1",
                "\u6587\u672c": "\u5fc3\u6897\u6025\u6551 - \u4eba\u6c11\u7f51",
            }
        }
    ]
    urls, headlines = _existing_leads(rows)
    assert urls == {"https://a.cn/1"}
    assert (
        _headline_key("\u5fc3\u6897\u6025\u6551 - \u5176\u4ed6\u5a92\u4f53")
        in headlines
    )


def test_queue_uses_catalog_preserves_feishu_format_and_does_not_need_llm(
    monkeypatch, tmp_path
):
    from condenseit.services import health_review_queue as module

    catalog = tmp_path / "accounts.yaml"
    catalog.write_text("accounts:\n- {id: a, name: News}\n", encoding="utf-8")
    config = AppConfig(
        wechat_sources=WechatSourcesConfig(
            enabled=True,
            catalog_path=str(catalog),
            keywords=["\u5fc3\u6897"],
            hypertension_max_fraction=0,
        )
    )
    monkeypatch.setattr(module, "load_config", lambda _: config)
    database = tmp_path / "review.db"
    monkeypatch.setattr(module, "ContentStore", lambda: ContentStore(database))
    monkeypatch.setenv("FEISHU_BITABLE_APP_TOKEN", "base")
    monkeypatch.setenv("FEISHU_REVIEW_TABLE_ID", "table")
    monkeypatch.setattr(module, "_token", lambda _: "token")
    monkeypatch.setattr(module, "_ensure_fields", lambda *_: None)
    monkeypatch.setattr(module, "_records", lambda *_: [])
    written = []
    monkeypatch.setattr(
        module, "_api", lambda *args, **kwargs: written.append(kwargs["json"]["fields"])
    )

    class Collector:
        def __init__(self, accounts, settings, **kwargs):
            assert accounts[0].name == "News"
            assert settings.lookback_days == 90

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def collect_all_with_health(self):
            base = {
                "content": "\u6458\u5f55",
                "content_hash": "one",
                "source": "News",
                "_source_priority": 1,
                "category": "\u5fc3\u8111\u8840\u7ba1\u516c\u4f17\u53f7\u5019\u9009",
                "published_at": (datetime.now(UTC) - timedelta(days=70)).isoformat(),
                "collected_at": datetime.now(UTC).isoformat(),
            }
            return [
                {
                    **base,
                    "title": "\u5fc3\u6897\u6025\u6551\u4e09\u4e2a\u8981\u70b9",
                    "url": "https://mp.weixin.qq.com/s/1",
                },
                {
                    **base,
                    "content_hash": "two",
                    "title": "\u9ad8\u8840\u538b\u7ba1\u7406",
                    "url": "https://mp.weixin.qq.com/s/2",
                },
                {
                    **base,
                    "content_hash": "three",
                    "title": "\u5fc3\u6897\u7f51\u7ad9\u7a3f",
                    "url": "https://news.example.cn/a",
                },
            ], []

    monkeypatch.setattr(module, "WechatCollector", Collector)
    result = run_review_queue(target=10)
    assert result["count"] == result["added"] == 1
    assert result["status"] == "partial"
    assert result["blocked_reason"] is None
    assert result["catalog_accounts"] == 1 and result["lookback_days"] == 90
    assert written[0]["\u5ba1\u6838\u72b6\u6001"] == "\u5f85\u5ba1"
    assert written[0]["\u6765\u6e90\u94fe\u63a5"] == "https://mp.weixin.qq.com/s/1"
    assert "excerpt" in written[0]["\u521d\u7b5b\u63d0\u793a"]
    assert (
        "\u5185\u5bb9\u6458\u5f55" in written[0]
        and "\u6392\u5e8f\u5206\u6570" in written[0]
    )
    reopened = ContentStore(database)
    try:
        assert reopened.db.execute("SELECT count(*) FROM digests").fetchone()[0] == 0
    finally:
        reopened.close()


def test_queue_resumes_after_challenge_and_keeps_quota_deferred_candidates(
    monkeypatch, tmp_path
):
    from condenseit.services import health_review_queue as module

    catalog = tmp_path / "accounts.yaml"
    catalog.write_text(
        "accounts:\n- {id: a, name: First}\n- {id: b, name: Second}\n",
        encoding="utf-8",
    )
    config = AppConfig(
        wechat_sources=WechatSourcesConfig(
            enabled=True, catalog_path=str(catalog), keywords=["heart"]
        )
    )
    database = tmp_path / "review.db"
    monkeypatch.setattr(module, "load_config", lambda _: config)
    monkeypatch.setattr(module, "ContentStore", lambda: ContentStore(database))
    monkeypatch.setenv("FEISHU_BITABLE_APP_TOKEN", "base")
    monkeypatch.setenv("FEISHU_REVIEW_TABLE_ID", "table")
    monkeypatch.setattr(module, "_token", lambda _: "token")
    monkeypatch.setattr(module, "_ensure_fields", lambda *_: None)
    rows = []
    monkeypatch.setattr(module, "_records", lambda *_: list(rows))
    monkeypatch.setattr(
        module,
        "_api",
        lambda *args, **kw: rows.append({"fields": kw["json"]["fields"]}),
    )
    batches = []

    def article(title, number, source):
        return {
            "title": title,
            "url": f"https://mp.weixin.qq.com/s/{number}",
            "source": source,
            "_source_priority": 1,
            "content": f"excerpt {number}",
            "content_hash": str(number),
            "category": "news",
            "published_at": (datetime.now(UTC) - timedelta(days=7)).isoformat(),
            "collected_at": datetime.now(UTC).isoformat(),
        }

    class Collector:
        blocked_reason = None
        verification_url = None

        def __init__(self, accounts, settings, **kwargs):
            self.accounts = accounts
            self.checkpoint = kwargs["on_account"]
            batches.append([account.id for account in accounts])

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def collect_all_with_health(self):
            if len(batches) == 1:
                found = [
                    article(
                        "\u5fc3\u6897\u75c7\u72b6\u600e\u4e48\u8fa8\u8ba4", 1, "First"
                    ),
                    article(
                        "\u9ad8\u8840\u538b\u7684\u996e\u98df\u6ce8\u610f\u4e8b\u9879",
                        2,
                        "First",
                    ),
                ]
                self.checkpoint(self.accounts[0], found, None, False)
                self.blocked_reason = "verification"
                self.verification_url = "https://weixin.sogou.com/antispider/"
                self.checkpoint(self.accounts[1], [], self.blocked_reason, True)
                return found, [
                    (self.accounts[0].search_url, None, 2),
                    (self.accounts[1].search_url, self.blocked_reason, 0),
                ]
            found = [
                article("\u51a0\u5fc3\u75c5\u4e0e\u7761\u7720", 3, "Second"),
                article("\u5fc3\u8870\u7684\u65e5\u5e38\u8fd0\u52a8", 4, "Second"),
                article("\u623f\u98a4\u7684\u68c0\u67e5", 5, "Second"),
            ]
            self.checkpoint(self.accounts[0], found, None, False)
            return found, [(self.accounts[0].search_url, None, 3)]

    monkeypatch.setattr(module, "WechatCollector", Collector)
    first = run_review_queue(target=10)
    assert first["status"] == "blocked" and first["count"] == 1
    assert first["accounts_completed"] == 1 and first["next_account"] == 2
    assert first["verification_url"].endswith("/antispider/")
    second = run_review_queue(target=10)
    assert batches == [["a", "b"], ["b"]]
    assert second["count"] == 5 and second["added"] == 4
    assert second["accounts_completed"] == 2 and second["scan_complete"]
    assert second["next_account"] is None and second["resumed_from"] == 2
    assert len(rows) == 5
    assert any(
        row["fields"]["\u6587\u672c"].startswith("\u9ad8\u8840\u538b") for row in rows
    )
