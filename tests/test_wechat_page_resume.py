from datetime import UTC, datetime

import httpx

from condenseit.collectors.wechat import WechatCollector
from condenseit.config import WechatSourcesConfig
from condenseit.store.wechat_catalog import WechatAccount
from condenseit.store.wechat_scan import WechatScanState


def test_captcha_resumes_at_keyword_and_page_not_account_start(monkeypatch):
    monkeypatch.setattr("condenseit.collectors.wechat.time.sleep", lambda _: None)
    account = WechatAccount(id="a", name="News")
    settings = WechatSourcesConfig(
        keywords=["heart", "stroke"], search_all_keywords=True, pages_per_account=3
    )
    stamp = int(datetime.now(UTC).timestamp())

    def result(page):
        return (
            '<ul class="news-list"><li><h3>'
            f'<a href="https://mp.weixin.qq.com/s/{page}">heart {page}</a></h3>'
            '<span class="all-time-y2">News</span>'
            f'<script>timeConvert("{stamp}")</script></li></ul>'
        )

    checkpoints = []

    def first_response(request):
        page = int(request.url.params["page"])
        return httpx.Response(
            200,
            text="\u8bf7\u8f93\u5165\u9a8c\u8bc1\u7801" if page == 3 else result(page),
        )

    with WechatCollector(
        [account],
        settings,
        on_page=lambda a, rows, pos: checkpoints.append((list(rows), dict(pos))),
    ) as collector:
        collector._client.close()
        collector._client = httpx.Client(transport=httpx.MockTransport(first_response))
        collected, health = collector.collect_all_with_health()
        assert collector.blocked_reason and health[0][1]
    assert len(collected) == 2
    assert checkpoints[-1][1] == {"keyword": 0, "page": 3}
    assert len(checkpoints[-1][0]) == 2
    requests = []

    def second_response(request):
        requests.append(request)
        return httpx.Response(200, text='<ul class="news-list"></ul>')

    with WechatCollector(
        [account],
        settings,
        cached_articles=collected,
        search_positions={"a": checkpoints[-1][1]},
    ) as resumed:
        resumed._client.close()
        resumed._client = httpx.Client(transport=httpx.MockTransport(second_response))
        assert resumed.collect_all_with_health()[0] == []
        assert resumed.blocked_reason is None
    assert len(requests) == 2
    assert requests[0].url.params["page"] == "3"
    assert requests[0].url.params["query"] == '"News" heart'
    assert requests[1].url.params["page"] == "1"
    assert requests[1].url.params["query"] == '"News" stroke'


def test_old_checkpoints_load_and_page_cursor_round_trips():
    old = WechatScanState(signature="old", keyword_date="2026-10-15")
    assert old.search_positions == {}
    old.search_positions["a"] = {"keyword": 1, "page": 10}
    restored = WechatScanState.model_validate_json(old.model_dump_json())
    assert restored.search_positions == {"a": {"keyword": 1, "page": 10}}
