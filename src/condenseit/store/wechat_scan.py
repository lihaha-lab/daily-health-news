"""One resumable daily account scan, scoped to its Feishu review destination."""

import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, ValidationError

from condenseit.config import WechatSourcesConfig
from condenseit.store.database import ContentStore
from condenseit.store.wechat_catalog import WechatAccount, article_url_is_wechat


class WechatScanState(BaseModel):
    signature: str
    cursor: int = Field(default=0, ge=0)
    keyword_date: date
    articles: dict[str, dict] = Field(default_factory=dict)
    search_positions: dict[str, dict[str, int]] = Field(default_factory=dict)

    def remember(self, articles: list[dict]) -> None:
        for article in articles:
            self.articles[str(article["url"])] = article


def load_scan_state(
    store: ContentStore,
    destination: str,
    day: date,
    timezone: str,
    accounts: list[WechatAccount],
    settings: WechatSourcesConfig,
    *,
    start_account: int | None = None,
) -> tuple[str, WechatScanState]:
    key = "wechat_review_scan:" + hashlib.sha256(destination.encode()).hexdigest()[:16]
    profile = {
        "day": day.isoformat(),
        "timezone": timezone,
        "accounts": [account.model_dump() for account in accounts],
        "keywords": settings.keywords,
        "pages": settings.pages_per_account,
        "lookback_days": settings.lookback_days,
        "lookback_months": settings.lookback_months,
        "search_all_keywords": settings.search_all_keywords,
    }
    signature = hashlib.sha256(
        json.dumps(profile, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()
    state = None
    try:
        saved = WechatScanState.model_validate_json(store.get_setting(key, "{}"))
        if saved.signature == signature and saved.cursor <= len(accounts):
            state = saved
    except ValidationError:
        pass
    if state is None:
        state = WechatScanState(
            signature=signature, keyword_date=datetime.now(UTC).date()
        )
        # Recover today's pre-checkpoint discoveries, including quota-deferred leads.
        lower = datetime.combine(day, time(), ZoneInfo(timezone)).astimezone(UTC)
        upper = datetime.combine(
            day + timedelta(days=1), time(), ZoneInfo(timezone)
        ).astimezone(UTC)
        by_name = {account.name: account for account in accounts}
        for row in store.db.query(
            "SELECT * FROM articles WHERE collected_at >= ? AND collected_at < ?",
            [lower.isoformat(), upper.isoformat()],
        ):
            account = by_name.get(str(row.get("source") or ""))
            if account and article_url_is_wechat(str(row["url"])):
                state.remember(
                    [
                        {
                            **row,
                            "_source_id": account.id,
                            "_source_priority": account.authority_score,
                        }
                    ]
                )
    if start_account is not None:
        if not 1 <= start_account <= len(accounts):
            raise ValueError("start_account must identify a selected account")
        state.cursor = start_account - 1
    store.set_setting(key, state.model_dump_json())
    return key, state
