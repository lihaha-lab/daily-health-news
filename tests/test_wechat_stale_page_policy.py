from datetime import UTC, datetime, timedelta

import httpx
import pytest

from condenseit.collectors.wechat import WechatCollector
from condenseit.config import WechatSourcesConfig
from condenseit.store.wechat_catalog import WechatAccount


def page(age_days, publisher="Other"):
    stamp = int((datetime.now(UTC) - timedelta(days=age_days)).timestamp())
    return (
        '<ul class="news-list"><li><h3>'
        '<a href="/link?article=1">heart news</a></h3>'
        f'<span class="all-time-y2">{publisher}</span>'
        f'<script>timeConvert("{stamp}")</script></li></ul>'
    )


def run_pages(monkeypatch, respond, *, keywords=None, position=None):
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", lambda _: None)
    settings = WechatSourcesConfig(
        keywords=keywords or ["heart"],
        search_all_keywords=True,
        pages_per_account=8,
        lookback_days=62,
        lookback_months=2,
        stale_pages_before_skip=2,
    )
    requests, positions = [], []

    def transport(request):
        requests.append(request)
        assert request.url.path == "/weixin", "Old article links must never be opened"
        return httpx.Response(200, text=respond(request))

    with WechatCollector(
        [WechatAccount(id="a", name="News")],
        settings,
        search_positions={"a": position} if position else None,
        on_page=lambda _a, _rows, pos: positions.append(dict(pos)),
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(transport))
        articles, _health = collector.collect_all_with_health()
    return collector, articles, requests, positions


def test_two_old_pages_skip_keyword_not_remaining_keywords(monkeypatch):
    def respond(request):
        return page(800) if request.url.params["query"].endswith("heart") else ""

    collector, articles, requests, positions = run_pages(
        monkeypatch, respond, keywords=["heart", "stroke"]
    )
    assert articles == [] and collector.blocked_reason is None
    assert [(r.url.params["query"], r.url.params["page"]) for r in requests] == [
        ('"News" heart', "1"),
        ('"News" heart', "2"),
        ('"News" stroke', "1"),
    ]
    assert positions[:2] == [
        {"keyword": 0, "page": 2, "stale_pages": 1},
        {"keyword": 1, "page": 1},
    ]
    assert collector.coverage[1]["early_stop_reason"] == "consecutive_stale_pages"


@pytest.mark.parametrize(
    "middle", [page(1), '<ul class="news-list"><li>Unknown date</li></ul>']
)
def test_recent_or_unknown_date_resets_stale_streak(monkeypatch, middle):
    collector, _articles, requests, _positions = run_pages(
        monkeypatch,
        lambda request: middle if request.url.params["page"] == "2" else page(800),
    )
    assert [r.url.params["page"] for r in requests] == ["1", "2", "3", "4"]
    assert collector.coverage[-1]["early_stop_reason"] == "consecutive_stale_pages"


def test_stale_streak_survives_verification_resume(monkeypatch):
    collector, _articles, requests, positions = run_pages(
        monkeypatch,
        lambda _r: page(800),
        position={"keyword": 0, "page": 2, "stale_pages": 1},
    )
    assert len(requests) == 1 and requests[0].url.params["page"] == "2"
    assert positions == [{"keyword": 1, "page": 1}]
    assert collector.coverage[-1]["early_stop_reason"] == "consecutive_stale_pages"


def test_matching_publisher_old_news_is_never_resolved(monkeypatch):
    _collector, articles, requests, _positions = run_pages(
        monkeypatch, lambda _r: page(800, publisher="News")
    )
    assert articles == [] and len(requests) == 2
