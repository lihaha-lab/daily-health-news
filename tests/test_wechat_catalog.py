from datetime import date
from pathlib import Path

import pytest
import yaml

from condenseit.config import load_config
from condenseit.store.wechat_catalog import (
    WechatCatalog,
    article_url_is_wechat,
    load_wechat_catalog,
    select_accounts,
)


def test_seed_catalog_preserves_all_records_and_merges_duplicate_identity():
    path = Path(__file__).resolve().parents[1] / "config/topic-packs/health/config.yaml"
    config = load_config(path)
    catalog = load_wechat_catalog(config.wechat_sources.catalog_path)
    seed_ids = {f"wx_{index:04d}" for index in range(1, 541)}
    assert seed_ids <= {account.id for account in catalog.accounts}
    assert len(catalog.accounts) == catalog.meta["account_count"]
    assert len(catalog.active_accounts()) == len(catalog.accounts) - 1
    assert len(
        select_accounts(
            catalog, config.wechat_sources.max_accounts_per_run, date.today()
        )
    ) == config.wechat_sources.max_accounts_per_run
    assert len(config.feeds) == len(config.google_news) == 0
    assert config.wechat_sources.lookback_months == 2
    assert any(account.name == "人民日报" for account in catalog.active_accounts())


def test_sports_sources_share_the_catalog_without_duplicating_existing_news_sources():
    path = Path(__file__).resolve().parents[1] / "config/topic-packs/health/config.yaml"
    config = load_config(path)
    catalog = load_wechat_catalog(config.wechat_sources.catalog_path)
    accounts = catalog.active_accounts()
    names = {account.name for account in accounts}
    assert {"跑步吧", "跑步学院", "悦跑圈", "咕咚", "咕咚跑", "爱燃烧"} <= names
    assert sum(account.name == "闪电新闻" for account in accounts) == 1
    assert all(
        account.search_keywords for account in accounts if "体育" in account.tags
    )


def test_duplicate_metadata_and_enabled_flag_are_merged():
    catalog = WechatCatalog.model_validate(
        {
            "accounts": [
                {
                    "id": "a",
                    "name": "甲报",
                    "priority": "core",
                    "tags": ["新闻"],
                    "search_keywords": ["心梗"],
                },
                {
                    "id": "b",
                    "name": "甲报",
                    "tags": ["健康"],
                    "city": "深圳",
                    "search_keywords": ["猝死", "心梗"],
                },
            ]
        }
    )
    assert len(catalog.active_accounts()) == 1
    account = catalog.active_accounts()[0]
    assert account.tags == ["新闻", "健康"]
    assert account.city == "深圳"
    assert account.search_keywords == ["心梗", "猝死"]
    catalog.accounts[1].enabled = False
    assert catalog.active_accounts() == []


def test_catalog_changes_reload_without_hardcoded_names(tmp_path):
    path = tmp_path / "accounts.yaml"
    path.write_text(
        yaml.safe_dump({"accounts": [{"id": "a", "name": "甲报"}]}), encoding="utf-8"
    )
    assert load_wechat_catalog(path).active_accounts()[0].name == "甲报"
    path.write_text(
        yaml.safe_dump({"accounts": [{"id": "b", "name": "乙报"}]}), encoding="utf-8"
    )
    assert load_wechat_catalog(path).active_accounts()[0].name == "乙报"


def test_duplicate_ids_are_reported(tmp_path):
    path = tmp_path / "accounts.yaml"
    path.write_text(
        "accounts:\n- {id: a, name: A}\n- {id: a, name: B}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate account IDs"):
        load_wechat_catalog(path)


def test_catalog_reference_is_relative_to_config_not_current_directory(tmp_path):
    folder = tmp_path / "topic"
    folder.mkdir()
    (folder / "accounts.yaml").write_text("accounts: []\n", encoding="utf-8")
    config_path = folder / "config.yaml"
    config_path.write_text(
        "wechat_sources:\n  enabled: true\n"
        "  catalog_path: accounts.yaml\n  keywords: [heart]\n",
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert Path(config.wechat_sources.catalog_path) == folder / "accounts.yaml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8")
        + "feeds:\n- url: https://example.com/feed\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="legacy news sources"):
        load_config(config_path)


@pytest.mark.parametrize(
    "url",
    [
        "http://mp.weixin.qq.com/s/1",
        "https://evil.example/s/1",
        "https://mp.weixin.qq.com/",
        "https://mp.weixin.qq.com:bad/s/a",
        "https://mp.weixin.qq.com.evil.example/s/a",
    ],
)
def test_article_links_must_be_original_wechat_articles(url):
    assert not article_url_is_wechat(url)
    assert article_url_is_wechat("https://mp.weixin.qq.com/s/abc")


def test_rotation_covers_normal_and_core_accounts():
    catalog = WechatCatalog.model_validate(
        {
            "accounts": [
                {"id": str(index), "name": str(index), "priority": priority}
                for index, priority in enumerate(
                    ["core"] * 8 + ["high"] * 12 + ["normal"] * 5
                )
            ]
        }
    )
    selections = [
        select_accounts(catalog, 10, date(2026, 10, day)) for day in range(1, 9)
    ]
    assert all(
        len(batch) == len({account.id for account in batch}) == 10
        for batch in selections
    )
    assert all(
        {account.priority for account in batch} == {"core", "high", "normal"}
        for batch in selections
    )
    assert {account.id for batch in selections for account in batch} == {
        str(i) for i in range(25)
    }
