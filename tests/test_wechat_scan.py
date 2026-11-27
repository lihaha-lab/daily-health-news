from datetime import date

from condenseit.config import WechatSourcesConfig
from condenseit.store.database import ContentStore
from condenseit.store.wechat_catalog import WechatAccount
from condenseit.store.wechat_scan import load_scan_state


def test_checkpoint_keeps_pending_leads_and_resumes_at_account_26(tmp_path):
    store = ContentStore(tmp_path / "scan.db")
    accounts = [WechatAccount(id=str(i), name=str(i)) for i in range(539)]
    settings = WechatSourcesConfig(keywords=["heart"])
    day = date(2026, 10, 13)
    try:
        key, scan = load_scan_state(
            store,
            "base/table",
            day,
            "Pacific/Auckland",
            accounts,
            settings,
            start_account=26,
        )
        assert scan.cursor == 25
        scan.remember([{"url": "https://mp.weixin.qq.com/s/one", "title": "heart"}])
        store.set_setting(key, scan.model_dump_json())
        _, resumed = load_scan_state(
            store, "base/table", day, "Pacific/Auckland", accounts, settings
        )
        assert resumed.cursor == 25 and len(resumed.articles) == 1
        resumed.cursor = 26
        store.set_setting(key, resumed.model_dump_json())
        _, again = load_scan_state(
            store, "base/table", day, "Pacific/Auckland", accounts, settings
        )
        assert again.cursor == 26
        _, tomorrow = load_scan_state(
            store,
            "base/table",
            date(2026, 10, 14),
            "Pacific/Auckland",
            accounts,
            settings,
        )
        assert tomorrow.cursor == 0 and tomorrow.articles == {}
    finally:
        store.close()


def test_checkpoint_recovers_same_local_day_only_and_preserves_priority(tmp_path):
    store = ContentStore(tmp_path / "scan.db")
    article = {
        "url": "https://mp.weixin.qq.com/s/one",
        "title": "heart",
        "source": "News",
        "content": "excerpt",
        "content_hash": "one",
        "category": "news",
        "published_at": "2026-10-08T00:00:00+00:00",
        "collected_at": "2026-10-12T23:00:00+00:00",
    }
    try:
        store.deduplicate([article])
        accounts = [WechatAccount(id="one", name="News", priority="core")]
        settings = WechatSourcesConfig(keywords=["heart"])
        key, state = load_scan_state(
            store,
            "base/table",
            date(2026, 10, 13),
            "Pacific/Auckland",
            accounts,
            settings,
        )
        assert state.articles[article["url"]]["_source_priority"] == 3
        state.cursor = 1
        store.set_setting(key, state.model_dump_json())
        other_key, other = load_scan_state(
            store,
            "base/other",
            date(2026, 10, 13),
            "Pacific/Auckland",
            accounts,
            settings,
        )
        assert other_key != key and other.cursor == 0
        _, changed = load_scan_state(
            store,
            "base/table",
            date(2026, 10, 13),
            "Pacific/Auckland",
            accounts,
            settings.model_copy(update={"keywords": ["stroke"]}),
        )
        assert changed.cursor == 0
        _, later = load_scan_state(
            store,
            "base/table",
            date(2026, 10, 14),
            "Pacific/Auckland",
            accounts,
            settings,
        )
        assert later.articles == {}
    finally:
        store.close()
