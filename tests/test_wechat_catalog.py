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
    assert (
        len(
            select_accounts(
                catalog, config.wechat_sources.max_accounts_per_run, date.today()
            )
        )
        == config.wechat_sources.max_accounts_per_run
    )
    assert len(config.feeds) == len(config.google_news) == 0
    assert config.health_review.desktop_only
    assert any(
        account.name == "\u4eba\u6c11\u65e5\u62a5"
        for account in catalog.active_accounts()
    )


def test_sports_sources_share_the_catalog_without_duplicating_existing_news_sources():
    path = Path(__file__).resolve().parents[1] / "config/topic-packs/health/config.yaml"
    config = load_config(path)
    catalog = load_wechat_catalog(config.wechat_sources.catalog_path)
    accounts = catalog.active_accounts()
    names = {account.name for account in accounts}
    assert {
        "\u8dd1\u6b65\u5427",
        "\u8dd1\u6b65\u5b66\u9662",
        "\u60a6\u8dd1\u5708",
        "\u5495\u549a",
        "\u5495\u549a\u8dd1",
        "\u7231\u71c3\u70e7",
    } <= names
    assert sum(account.name == "\u95ea\u7535\u65b0\u95fb" for account in accounts) == 1
    assert all(
        account.search_keywords
        for account in accounts
        if "\u4f53\u80b2" in account.tags
    )


def test_duplicate_metadata_and_enabled_flag_are_merged():
    catalog = WechatCatalog.model_validate(
        {
            "accounts": [
                {
                    "id": "a",
                    "name": "\u7532\u62a5",
                    "priority": "core",
                    "tags": ["\u65b0\u95fb"],
                    "search_keywords": ["\u5fc3\u6897"],
                },
                {
                    "id": "b",
                    "name": "\u7532\u62a5",
                    "tags": ["\u5065\u5eb7"],
                    "city": "\u6df1\u5733",
                    "search_keywords": ["\u731d\u6b7b", "\u5fc3\u6897"],
                },
            ]
        }
    )
    assert len(catalog.active_accounts()) == 1
    account = catalog.active_accounts()[0]
    assert account.tags == ["\u65b0\u95fb", "\u5065\u5eb7"]
    assert account.city == "\u6df1\u5733"
    assert account.search_keywords == ["\u5fc3\u6897", "\u731d\u6b7b"]
    catalog.accounts[1].enabled = False
    assert catalog.active_accounts() == []


def test_catalog_changes_reload_without_hardcoded_names(tmp_path):
    path = tmp_path / "accounts.yaml"
    path.write_text(
        yaml.safe_dump({"accounts": [{"id": "a", "name": "\u7532\u62a5"}]}),
        encoding="utf-8",
    )
    assert load_wechat_catalog(path).active_accounts()[0].name == "\u7532\u62a5"
    path.write_text(
        yaml.safe_dump({"accounts": [{"id": "b", "name": "\u4e59\u62a5"}]}),
        encoding="utf-8",
    )
    assert load_wechat_catalog(path).active_accounts()[0].name == "\u4e59\u62a5"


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
