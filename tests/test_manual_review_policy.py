import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from click.testing import CliRunner

from condenseit.cli import cli
from condenseit.collectors.wechat import WechatCollector
from condenseit.config import WechatSourcesConfig, load_config
from condenseit.services.health_review_queue import _review_feedback
from condenseit.services.review_policy import (
    FEEDBACK_KEY,
    advance_batch,
    feedback_adjustment,
    feedback_profile,
    publication_cutoff,
    published_time,
    review_batch,
)
from condenseit.store.wechat_catalog import WechatAccount, WechatCatalog


class MemoryStore:
    def __init__(self):
        self.values = {}

    def get_setting(self, key, default=""):
        return self.values.get(key, default)

    def set_setting(self, key, value):
        self.values[key] = value

    def has_article(self, url):
        return True

    def import_ratings_pairs(self, pairs):
        self.ratings = pairs
        return len(pairs)


def test_health_profile_uses_desktop_workbench():
    settings = load_config("config/topic-packs/health/config.yaml")
    assert settings.health_review.desktop_only
    assert settings.wechat_sources.catalog_path
    assert not settings.wechat_sources.sequential_batches


@pytest.mark.parametrize("command", ["review-run", "run"])
def test_health_profile_blocks_old_cli_entry_points(command):
    result = CliRunner().invoke(
        cli, [command, "--config", "config/topic-packs/health/config.yaml"]
    )
    assert result.exit_code == 1
    assert "workbench/open-workbench.cmd" in result.output


@pytest.mark.parametrize(
    "now,expected",
    [
        (datetime(2026, 10, 15, 4, tzinfo=UTC), "2026-08-14T12:00:00+00:00"),
        (datetime(2026, 4, 30, 4, tzinfo=UTC), "2026-02-27T11:00:00+00:00"),
    ],
)
def test_two_calendar_months_and_nz_midnight(now, expected):
    settings = WechatSourcesConfig(lookback_days=62, lookback_months=2)
    assert publication_cutoff(now, settings).isoformat() == expected


def test_batch_is_50_stable_per_day_and_continues_without_skipping_days():
    catalog = WechatCatalog(
        accounts=[WechatAccount(id=str(i), name=f"N{i}") for i in range(120)]
    )
    store = MemoryStore()
    batch, key = review_batch(catalog, 50, date(2026, 10, 15), store, "destination")
    assert len(batch) == 50 and len({a.id for a in batch}) == 50
    for account in batch:
        advance_batch(store, key, account, catalog)
    again, _ = review_batch(catalog, 50, date(2026, 10, 15), store, "destination")
    assert again == batch
    following, _ = review_batch(catalog, 50, date(2026, 10, 20), store, "destination")
    assert following[0].id == catalog.active_accounts()[50].id


def test_next_day_resumes_at_first_unfinished_account():
    catalog = WechatCatalog(
        accounts=[WechatAccount(id=str(i), name=f"N{i}") for i in range(80)]
    )
    store = MemoryStore()
    batch, key = review_batch(catalog, 50, date(2026, 10, 15), store, "a")
    advance_batch(store, key, batch[0], catalog)
    following, _ = review_batch(catalog, 50, date(2026, 10, 16), store, "a")
    assert following[0].id == batch[1].id


def test_feedback_reasons_are_rebuilt_and_blank_labels_are_not_negative():
    rows = [
        {
            "fields": {
                "\u6587\u672c": "\u75c5\u4f8b",
                "\u6765\u6e90\u94fe\u63a5": "https://example/a",
                "\u5ba1\u6838\u72b6\u6001": "\u5165\u9009",
            }
        },
        {
            "fields": {
                "\u6587\u672c": "\u730e\u5947",
                "\u6765\u6e90\u94fe\u63a5": "https://example/b",
                "\u5ba1\u6838\u72b6\u6001": "\u6dd8\u6c70",
                "\u6dd8\u6c70\u539f\u56e0": "\u6709\u4e9b\u8fc7\u4e8e\u730e\u5947",
            }
        },
        {
            "fields": {
                "\u5ba1\u6838\u72b6\u6001": "\u5f85\u5ba1",
                "\u6dd8\u6c70\u539f\u56e0": "\u793e\u4f1a\u65b0\u95fb",
            }
        },
    ]
    store = MemoryStore()
    _, count = _review_feedback(rows, store)
    profile = json.loads(store.get_setting(FEEDBACK_KEY))
    assert count == 2 and store.ratings[0][1] == 5
    assert len(profile["samples"]) == 2 and profile["active_rules"] == ["sensational"]
    assert (
        feedback_adjustment(
            {"title": "\u62a2\u6551\u5ba4\u62a5\u8b66\u60f3\u62bd\u70df"}, profile
        )[0]
        < 0
    )
    rows[1]["fields"]["\u5ba1\u6838\u72b6\u6001"] = "\u5165\u9009"
    _review_feedback(rows, store)
    assert json.loads(store.get_setting(FEEDBACK_KEY))["active_rules"] == []


def test_optional_rejection_reason_is_not_invented():
    profile = feedback_profile(
        [
            {
                "fields": {
                    "\u5ba1\u6838\u72b6\u6001": "\u6dd8\u6c70",
                    "\u6587\u672c": "\u68c0\u67e5",
                }
            }
        ]
    )
    assert profile["active_rules"] == []
    assert profile["samples"][0]["reason"] == ""


def test_all_keywords_multiple_pages_old_and_other_publishers_do_not_stop_search(
    monkeypatch,
):
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", lambda _: None)
    requests = []
    now = datetime.now(UTC)

    def body(publisher, days, title):
        stamp = int((now - timedelta(days=days)).timestamp())
        return (
            f'<ul class="news-list"><li><h3><a href="/link">{title}</a></h3>'
            f'<span class="all-time-y2">{publisher}</span>'
            f'<script>timeConvert("{stamp}")</script></li></ul>'
        )

    def respond(request):
        requests.append(request)
        page = int(request.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, text=body("\u5176\u4ed6\u53f7", 1, "not ours"))
        if page == 2:
            return httpx.Response(200, text=body("N", 70, "too old"))
        if page == 3:
            return httpx.Response(200, text=body("N", 2, request.url.params["query"]))
        return httpx.Response(200, text='<ul class="news-list"></ul>')

    settings = WechatSourcesConfig(
        keywords=["heart", "stroke"],
        search_all_keywords=True,
        pages_per_account=5,
        lookback_days=62,
        lookback_months=2,
    )
    with WechatCollector([WechatAccount(id="n", name="N")], settings) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(respond))
        monkeypatch.setattr(
            collector,
            "_article_link",
            lambda _: f"https://mp.weixin.qq.com/s/{len(requests)}",
        )
        articles, health = collector.collect_all_with_health()
    assert len(requests) == 8 and len(articles) == 2 and health[0][1] is None
    assert all(
        row["published_at"] >= (now - timedelta(days=7)).isoformat() for row in articles
    )
    assert not any(row["page_limit_reached"] for row in collector.coverage)


def test_pagination_cap_is_reported_as_incomplete(monkeypatch):
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", lambda _: None)
    settings = WechatSourcesConfig(keywords=["heart"], pages_per_account=2)
    with WechatCollector([WechatAccount(id="n", name="N")], settings) as collector:
        collector._client.close()
        collector._client = httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200, text='<ul class="news-list"><li>other publisher</li></ul>'
                )
            )
        )
        assert collector.collect_all_with_health()[0] == []
        assert collector.coverage[-1]["page_limit_reached"]


def test_naive_publication_dates_are_normalized():
    assert published_time({"published_at": "2026-10-15"}).tzinfo == UTC


def test_manual_review_never_generates_digest(monkeypatch):
    from condenseit.web import digest_job

    monkeypatch.setattr(
        digest_job,
        "run_review_queue",
        lambda _: {
            "count": 3,
            "target": 100,
            "date": "2026-10-15",
            "status": "partial",
        },
    )

    def forbidden(*args, **kwargs):
        pytest.fail("A manual review run must not generate or publish a digest")

    monkeypatch.setattr(digest_job, "execute_digest", forbidden)
    monkeypatch.setattr(digest_job, "publish_digest", forbidden)
    manager = digest_job.DigestJobManager(store=MemoryStore(), manual_review_only=True)
    manager._run(dry_run=False, skip_deploy=False)
    assert manager.snapshot()["state"] == "completed"
    manager._run(dry_run=True, skip_deploy=False)
    assert manager.snapshot()["state"] == "failed"


def test_manual_profile_disables_scheduler_even_if_database_enabled(
    monkeypatch, tmp_path
):
    from fastapi.testclient import TestClient

    from condenseit.store.database import ContentStore
    from condenseit.web.app import create_app

    monkeypatch.setenv("CONDENSEIT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONDENSEIT_AUTH_PASSWORD", "test-only")
    monkeypatch.setenv("CONDENSEIT_SCHEDULER_ENABLED", "1")
    store = ContentStore(tmp_path / "condenseit.db")
    store.set_setting("scheduler_enabled", "1")
    store.close()
    client = TestClient(create_app("config/topic-packs/health/config.yaml"))
    response = client.get(
        "/api/config/schedule", headers={"Authorization": "Bearer test-only"}
    )
    assert response.status_code == 200 and response.json()["enabled"] is False
    run = client.post("/api/digest/run", headers={"Authorization": "Bearer test-only"})
    assert run.status_code == 409
    assert "workbench/open-workbench.cmd" in run.json()["message"]
