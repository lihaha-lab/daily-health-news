"""Load the editable account catalog without treating metadata as instructions."""

import logging
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode, urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field

PRIORITY_ORDER = {"core": 0, "high": 1, "normal": 2}
logger = logging.getLogger(__name__)


def article_url_is_wechat(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.hostname == "mp.weixin.qq.com"
        and (parsed.path == "/s" or parsed.path.startswith("/s/"))
        and parsed.username is None
        and port in (None, 443)
    )


class WechatAccount(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    province: str = ""
    city: str | None = None
    category: str = ""
    ownership: str = ""
    priority: Literal["core", "high", "normal"] = "normal"
    enabled: bool = True
    organization_hint: str | None = None
    verified_entity: str | None = None
    wechat_id: str | None = None
    wechat_direct_url: str | None = None
    wechat_article_url: str | None = None
    wechat_search_url: str | None = None
    official_site: str | None = None
    verification_status: str = "seed_unverified"
    tags: list[str] = Field(default_factory=list)
    search_keywords: list[str] = Field(default_factory=list)
    notes: str | None = None
    verification_sources: list[dict] = Field(default_factory=list)

    @property
    def search_url(self) -> str:
        return "https://weixin.sogou.com/weixin?" + urlencode(
            {"type": 1, "query": self.name}
        )

    @property
    def authority_score(self) -> int:
        return 3 - PRIORITY_ORDER[self.priority]


class WechatCatalog(BaseModel):
    meta: dict = Field(default_factory=dict)
    accounts: list[WechatAccount]

    def active_accounts(self) -> list[WechatAccount]:
        """Merge repeated identities, retaining the stronger record and tags."""
        grouped: dict[str, WechatAccount] = {}
        for account in self.accounts:
            key = (account.wechat_id or account.name).strip().casefold()
            if key not in grouped:
                grouped[key] = account.model_copy(deep=True)
                continue
            current = grouped[key]
            if PRIORITY_ORDER[account.priority] < PRIORITY_ORDER[current.priority]:
                current.priority = account.priority
            for field in ("aliases", "tags", "search_keywords", "verification_sources"):
                values = getattr(current, field)
                values.extend(
                    value for value in getattr(account, field) if value not in values
                )
            current.enabled = current.enabled and account.enabled
            for field in (
                "city",
                "wechat_id",
                "wechat_article_url",
                "verified_entity",
                "official_site",
            ):
                if not getattr(current, field) and getattr(account, field):
                    setattr(current, field, getattr(account, field))
        return sorted(
            (account for account in grouped.values() if account.enabled),
            key=lambda account: (PRIORITY_ORDER[account.priority], account.id),
        )


def load_wechat_catalog(path: str | Path) -> WechatCatalog:
    source = Path(path)
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    catalog = WechatCatalog.model_validate(raw)
    ids = [account.id for account in catalog.accounts]
    if len(set(ids)) != len(ids):
        raise ValueError("WeChat catalog contains duplicate account IDs")
    declared = catalog.meta.get("account_count")
    if declared is not None and int(declared) != len(catalog.accounts):
        logger.info(
            "Catalog metadata count is %s; actual records: %d",
            declared,
            len(catalog.accounts),
        )
    return catalog


def select_accounts(
    catalog: WechatCatalog, limit: int, on_date: date
) -> list[WechatAccount]:
    """Rotate all priority groups so lower-priority accounts are not starved."""
    accounts = catalog.active_accounts()
    if len(accounts) <= limit:
        return accounts
    groups = {
        priority: [account for account in accounts if account.priority == priority]
        for priority in PRIORITY_ORDER
    }
    selected: list[WechatAccount] = []
    for priority, fraction in (("core", 0.5), ("high", 0.4), ("normal", 0.1)):
        group = groups[priority]
        count = min(len(group), max(1, int(limit * fraction)))
        start = on_date.toordinal() * count % len(group) if group else 0
        selected.extend(group[(start + index) % len(group)] for index in range(count))
    selected = selected[:limit]
    selected_ids = {account.id for account in selected}
    selected.extend(account for account in accounts if account.id not in selected_ids)
    return selected[:limit]
