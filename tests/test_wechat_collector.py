from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from condenseit.collectors.wechat import (
    WechatCollector,
    build_search_url,
    parse_search_results,
)
from condenseit.config import WechatSourcesConfig
from condenseit.store.wechat_catalog import WechatAccount


@pytest.fixture(autouse=True)
def no_real_wait(monkeypatch):
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", lambda _: None)


def test_search_year_is_not_a_required_article_keyword():
    account = WechatAccount(id="a", name="News")
    query = httpx.URL(build_search_url(account, "heart", page=2)).params
    assert query["query"] == '"News" heart'
    assert query["page"] == "2"


def test_search_requests_are_spaced_without_retrying_restrictions(monkeypatch):
    waits = []
    monkeypatch.setattr("condenseit.collectors.wechat.time.monotonic", lambda: 10.0)
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", waits.append)
    settings = WechatSourcesConfig(request_interval_seconds=3)
    with WechatCollector([], settings) as collector:
        collector._client.close()
        collector._client = httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, text="ok"))
        )
        collector._get_search_page("https://weixin.sogou.com/weixin")
        collector._get_search_page("https://weixin.sogou.com/link")
    assert waits == [3.0]


def test_account_keywords_override_shared_keywords_without_extra_requests():
    requests = []
    account = WechatAccount(
        id="a",
        name="\u8dd1\u6b65\u5427",
        search_keywords=["\u731d\u6b7b", "\u5012\u5730"],
    )
    settings = WechatSourcesConfig(keywords=["\u9ad8\u8840\u538b"])
    search_date = date(2026, 10, 14)

    def respond(request):
        requests.append(request)
        assert request.url.host == "weixin.sogou.com"
        return httpx.Response(200, text="<ul class='news-list'></ul>")

    with WechatCollector(
        [account], settings, account_offset=7, search_date=search_date
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(respond))
        assert collector.collect_all_with_health()[0] == []
    expected = account.search_keywords[(search_date.toordinal() + 7) % 2]
    assert len(requests) == 1
    assert str(requests[0].url) == build_search_url(account, expected)


def _result(publisher="\u7532\u62a5", age_days=70):
    timestamp = int((datetime.now(UTC) - timedelta(days=age_days)).timestamp())
    return f"""<ul class="news-list"><li>
    <h3><a href="/link?a=1">
    \u5fc3\u6897\u6709\u54ea\u4e9b\u8b66\u793a\u4fe1\u53f7
    </a></h3>
    <p class="txt-info">\u516c\u4f17\u53f7\u6587\u7ae0\u7684\u641c\u7d22\u6458\u5f55</p>
    <span class="all-time-y2">{publisher}</span>
    <script>document.write(timeConvert('{timestamp}'))</script>
    </li></ul>"""


def test_search_matches_catalog_alias_and_preserves_excerpt():
    account = WechatAccount(
        id="a", name="\u7532\u62a5", aliases=["\u7532\u62a5\u5065\u5eb7"]
    )
    rows = parse_search_results(_result("\u7532\u62a5\u5065\u5eb7"), account)
    assert rows[0]["source"] == "\u7532\u62a5"
    assert rows[0]["_content_origin"] == "search_excerpt"
    assert rows[0]["_source_priority"] == account.authority_score
    assert (
        parse_search_results(_result("\u7532\u62a5\u8425\u9500\u53f7"), account) == []
    )


def test_collector_accepts_70_day_article_without_visiting_original():
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url.host == "weixin.sogou.com"
        if request.url.path == "/weixin":
            return httpx.Response(200, text=_result())
        return httpx.Response(
            200,
            text="<script>var url='';url += 'https://mp.';"
            "url += 'weixin.qq.com/s/abc';</script>",
        )

    settings = WechatSourcesConfig(
        enabled=True, catalog_path="test", keywords=["\u5fc3\u6897"]
    )
    with WechatCollector(
        [WechatAccount(id="a", name="\u7532\u62a5")], settings
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(respond))
        articles, health = collector.collect_all_with_health()
    assert articles[0]["url"] == "https://mp.weixin.qq.com/s/abc"
    assert len(requests) == 2
    assert health[0][1:] == (None, 1)


def test_collector_rejects_older_than_90_days_before_following_link():
    settings = WechatSourcesConfig(
        enabled=True, catalog_path="test", keywords=["\u5fc3\u6897"]
    )

    def respond(request):
        assert request.url.path == "/weixin"
        return httpx.Response(200, text=_result(age_days=100))

    with WechatCollector(
        [WechatAccount(id="a", name="\u7532\u62a5")], settings
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(respond))
        articles, health = collector.collect_all_with_health()
    assert articles == []
    assert health[0][2] == 0


def test_search_access_restriction_stops_remaining_accounts():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(429)

    settings = WechatSourcesConfig(
        enabled=True, catalog_path="test", keywords=["\u5fc3\u6897"]
    )
    accounts = [WechatAccount(id=str(i), name=str(i)) for i in range(2)]
    with WechatCollector(accounts, settings) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(respond))
        articles, health = collector.collect_all_with_health()
    assert len(requests) == 1
    assert articles == [] and health[0][1]
    assert collector.blocked_reason == "Search service rate limit or access restriction"


def test_resuming_keeps_keyword_position_skips_cached_links_and_exposes_challenge():
    from datetime import date

    from condenseit.collectors.wechat import build_search_url

    accounts = [
        WechatAccount(id="a", name="\u7532\u62a5"),
        WechatAccount(id="b", name="\u4e59\u62a5"),
    ]
    body = _result()
    cached = parse_search_results(body, accounts[0])
    cached[0]["url"] = "https://mp.weixin.qq.com/s/one"
    requests = []
    events = []
    settings = WechatSourcesConfig(keywords=["heart", "stroke"])
    search_date = date(2026, 10, 12)

    def respond(request):
        requests.append(request)
        assert request.url.host == "weixin.sogou.com"
        assert request.url.path == "/weixin"
        if len(requests) == 1:
            return httpx.Response(200, text=body)
        return httpx.Response(
            302, headers={"location": "https://weixin.sogou.com/antispider/"}
        )

    def challenge(request):
        if request.url.path == "/antispider/":
            return httpx.Response(200, text="\u8bf7\u8f93\u5165\u9a8c\u8bc1\u7801")
        return respond(request)

    with WechatCollector(
        accounts,
        settings,
        account_offset=25,
        search_date=search_date,
        cached_articles=cached,
        on_account=lambda a, rows, error, blocked: events.append(
            (a.id, rows, error, blocked)
        ),
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(challenge))
        articles, health = collector.collect_all_with_health()
    expected_keyword = settings.keywords[(search_date.toordinal() + 25) % 2]
    assert str(requests[0].url) == build_search_url(accounts[0], expected_keyword)
    assert len(requests) == 2 and articles == []
    assert events[0] == ("a", [], None, False)
    assert events[1][0] == "b" and events[1][3] is True
    assert collector.verification_url == "https://weixin.sogou.com/antispider/"
    assert health[1][1] == "Search service requested verification"
