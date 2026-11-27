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
        "title": "心梗急救新闻",
        "url": "https://mp.weixin.qq.com/s/1",
        "published_at": (now - timedelta(days=70)).isoformat(),
    }
    assert _eligible(article, now, 90)
    assert not _eligible({**article, "title": "心理健康活动"}, now, 90)
    assert not _eligible({**article, "url": "http://mp.weixin.qq.com/s/1"}, now, 90)
    assert not _eligible(
        {**article, "published_at": (now - timedelta(days=91)).isoformat()}, now, 90
    )
    assert not _eligible(
        {**article, "title": "世界阿尔茨海默病日 - 阜外华中心血管病医院"}, now, 90
    )
    assert not _eligible({**article, "title": "心脏病义诊活动预告"}, now, 90)


def test_review_prioritizes_heart_news_over_risk_factor_news():
    assert _topic_score({"title": "41岁突发心梗"}) > _topic_score(
        {"title": "全国高血压日心血管科普"}
    )
    assert _topic_score({"title": "全国高血压日心血管科普"}) == 2
    assert _topic_score({"title": "跑步后突发高血压晕倒"}) == 2
    assert _is_wechat_article({"url": "https://mp.weixin.qq.com/s/abc"})
    assert not _is_wechat_article({"url": "https://www.thepaper.cn/a"})


@pytest.mark.parametrize(
    "title",
    [
        "42岁男子半马完赛后倒地离世",
        "20多岁跑步网红半马猝死，距离终点仅500米！",
        "跑者晨跑时突然昏倒，现场急救后送医",
        "男子打篮球后突然倒地，抢救无效",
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
    assert _topic_score(article) > _topic_score({"title": "高血压日常管理"})


@pytest.mark.parametrize(
    "title",
    [
        "半马报名开始，完赛奖牌发布",
        "跑步装备测评与训练营招生",
        "运动明星因癌症离世",
        "跑友遭遇车祸抢救无效离世",
        "游泳时溺水身亡",
        "半马运动员因热射病突然倒地离世",
        "跑步教练的父亲离世",
        "42岁男子倒地离世",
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
        "title": "42岁男子半马完赛后倒地离世",
        "url": "https://mp.weixin.qq.com/s/sports",
        "published_at": (now - timedelta(days=91)).isoformat(),
    }
    assert not _eligible(article, now, 90)
    assert "未明确病因，不推断为心梗或心源性猝死" in _review_hint(article)
    assert _topic_score(article) < _topic_score({"title": "跑步后突发心梗"})
    assert article["title"] == "42岁男子半马完赛后倒地离世"


def test_review_deduplicates_same_story_with_different_headline_wording():
    prior = [_story_title_tokens("41岁第三次心梗，血管怎么变老的")]
    assert _similar_story("41岁第3次心梗：血管为何变老？ - 地方报", prior)
    assert not _similar_story("心梗后如何科学运动", prior)


def test_same_event_anchors_deduplicate_short_and_long_rewrites():
    short = "41岁高三班主任突发心梗离世,200多名学生赶来送别"
    long = (
        "41岁中学老师心梗离世,师母一条朋友圈唤回200多名学生来送别:"
        "有人下班后哭着开了近2小时车前来,有人从外地打车赶回"
    )
    assert _similar_story(long, [_story_title_tokens(short)])
    assert _similar_story(short, [_story_title_tokens(long)])
    assert not _similar_story("41岁男子心梗后的运动指南", [_story_title_tokens(short)])


def test_publication_day_is_the_chinese_publishers_calendar_date():
    assert (
        _publication_day({"published_at": "2026-10-08T18:00:00+00:00"}) == "2026-10-09"
    )


def test_review_keeps_catalog_priority_version_of_same_story():
    articles = [
        {
            "title": "41岁第三次心梗，血管怎么变老的",
            "_source_priority": 1,
            "preference_score": 20,
        },
        {
            "title": "41岁第3次心梗：血管为何变老？",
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
                "采集日期": "2026-10-10",
                "来源链接": "https://a.cn/1",
                "审核状态": "入选",
            }
        },
        {
            "fields": {
                "采集日期": "2026-10-10",
                "来源链接": "https://a.cn/2",
                "审核状态": "淘汰",
            }
        },
        {
            "fields": {
                "采集日期": "2026-10-10",
                "来源链接": "https://a.cn/3",
                "审核状态": "待审",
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
                "采集日期": "2026-10-10",
                "来源链接": "https://a.cn/1",
                "文本": "心梗急救 - 人民网",
            }
        }
    ]
    urls, headlines = _existing_leads(rows)
    assert urls == {"https://a.cn/1"}
    assert _headline_key("心梗急救 - 其他媒体") in headlines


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
            keywords=["心梗"],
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
                "content": "摘录",
                "content_hash": "one",
                "source": "News",
                "_source_priority": 1,
                "category": "心脑血管公众号候选",
                "published_at": (datetime.now(UTC) - timedelta(days=70)).isoformat(),
                "collected_at": datetime.now(UTC).isoformat(),
            }
            return [
                {
                    **base,
                    "title": "心梗急救三个要点",
                    "url": "https://mp.weixin.qq.com/s/1",
                },
                {
                    **base,
                    "content_hash": "two",
                    "title": "高血压管理",
                    "url": "https://mp.weixin.qq.com/s/2",
                },
                {
                    **base,
                    "content_hash": "three",
                    "title": "心梗网站稿",
                    "url": "https://news.example.cn/a",
                },
            ], []

    monkeypatch.setattr(module, "WechatCollector", Collector)
    result = run_review_queue(target=10)
    assert result["count"] == result["added"] == 1
    assert result["status"] == "partial"
    assert result["blocked_reason"] is None
    assert result["catalog_accounts"] == 1 and result["lookback_days"] == 90
    assert written[0]["审核状态"] == "待审"
    assert written[0]["来源链接"] == "https://mp.weixin.qq.com/s/1"
    assert "摘录" in written[0]["初筛提示"]
    assert "内容摘录" in written[0] and "排序分数" in written[0]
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
                    article("心梗症状怎么辨认", 1, "First"),
                    article("高血压的饮食注意事项", 2, "First"),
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
                article("冠心病与睡眠", 3, "Second"),
                article("心衰的日常运动", 4, "Second"),
                article("房颤的检查", 5, "Second"),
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
    assert any(row["fields"]["文本"].startswith("高血压") for row in rows)
