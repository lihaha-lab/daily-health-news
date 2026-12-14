"""Collect cardiovascular news leads for human review in Feishu Base.

This path deliberately does not generate or publish a digest. A candidate is a
lead with an original publisher URL, not a verified medical claim.
"""

import json
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from condenseit.collectors.wechat import WechatCollector
from condenseit.config import (
    DESKTOP_WORKFLOW_MESSAGE,
    DesktopWorkflowOnlyError,
    load_config,
)
from condenseit.learning.preference_engine import PreferenceEngine
from condenseit.pipeline.orchestrator import _story_title_tokens
from condenseit.publishers.delivery import _request_with_retry
from condenseit.services.review_policy import (
    FEEDBACK_KEY,
    advance_batch,
    feedback_adjustment,
    feedback_profile,
    publication_cutoff,
    published_time,
    review_batch,
)
from condenseit.settings_overlay import apply_db_settings
from condenseit.store.database import ContentStore
from condenseit.store.sources import SourceRegistry
from condenseit.store.wechat_catalog import (
    article_url_is_wechat,
    load_wechat_catalog,
    select_accounts,
)
from condenseit.store.wechat_scan import load_scan_state

logger = logging.getLogger(__name__)

_TITLE_TERMS = (
    "\u5fc3\u810f",
    "\u5fc3\u8840\u7ba1",
    "\u5fc3\u6897",
    "\u5fc3\u808c\u6897",
    "\u5fc3\u8870",
    "\u5fc3\u5f8b",
    "\u5fc3\u6e90\u6027",
    "\u8111\u6897",
    "\u8111\u51fa\u8840",
    "\u5352\u4e2d",
    "\u4e2d\u98ce",
    "\u8840\u538b",
    "\u623f\u98a4",
    "\u51a0\u5fc3\u75c5",
    "\u731d\u6b7b",
    "\u80f8\u75db",
    "\u80f8\u95f7",
    "\u5fc3\u7ede\u75db",
    "\u5fc3\u80ba\u590d\u82cf",
    "AED",
    "\u52a8\u8109\u7ca5\u6837",
    "\u8840\u8102",
)
_PRIMARY_TERMS = (
    "\u5fc3\u6897",
    "\u5fc3\u808c\u6897",
    "\u5fc3\u810f\u9aa4\u505c",
    "\u5fc3\u6e90\u6027\u731d\u6b7b",
    "\u51a0\u5fc3\u75c5",
    "\u5fc3\u8870",
    "\u5fc3\u529b\u8870\u7aed",
    "\u5fc3\u5f8b\u5931\u5e38",
    "\u623f\u98a4",
    "\u5fc3\u810f\u75c5",
    "\u5fc3\u810f",
    "\u5fc3\u8840\u7ba1",
    "\u80f8\u75db",
    "\u80f8\u95f7",
)
_SECONDARY_TERMS = (
    "\u9ad8\u8840\u538b",
    "\u8840\u538b",
    "\u8840\u8102",
    "\u80c6\u56fa\u9187",
)
_BRAIN_TERMS = (
    "\u8111\u6897",
    "\u8111\u51fa\u8840",
    "\u8111\u5352\u4e2d",
    "\u4e2d\u98ce",
)
_SPORTS_CONTEXT_TERMS = (
    "\u8dd1\u6b65",
    "\u8dd1\u8005",
    "\u8dd1\u53cb",
    "\u9a6c\u62c9\u677e",
    "\u534a\u9a6c",
    "\u5168\u9a6c",
    "\u957f\u8dd1",
    "\u6668\u8dd1",
    "\u591c\u8dd1",
    "\u8d8a\u91ce\u8dd1",
    "\u8fd0\u52a8",
    "\u5065\u8eab",
    "\u6253\u7403",
    "\u7bee\u7403",
    "\u8db3\u7403",
    "\u7fbd\u6bdb\u7403",
    "\u9a91\u884c",
    "\u6e38\u6cf3",
)
_SPORTS_OTHER_CAUSES = (
    "\u8f66\u7978",
    "\u4ea4\u901a\u4e8b\u6545",
    "\u6eba\u6c34",
    "\u6eba\u4ea1",
    "\u5931\u6e29",
    "\u70ed\u5c04\u75c5",
    "\u4e2d\u6691",
    "\u9aa8\u6298",
    "\u5760\u843d",
    "\u89e6\u7535",
    "\u9047\u88ad",
    "\u67aa\u51fb",
    "\u764c\u75c7",
    "\u767d\u8840\u75c5",
    "\u8f7b\u751f",
)
_SPORTS_ACUTE_EVENT = re.compile(
    r"(?:\u7a81\u7136|\u7a81\u53d1|\u7a81\u906d).{0,8}(?:\u5012\u5730|\u6655\u5012|\u660f\u5012|\u660f\u53a5|\u6655\u53a5|\u660f\u8ff7|\u6b7b\u4ea1|\u79bb\u4e16|\u8eab\u4ea1)"
    r"|(?:\u5012\u5730|\u6655\u5012|\u660f\u5012|\u660f\u53a5|\u6655\u53a5|\u660f\u8ff7).{0,8}(?:\u79bb\u4e16|\u6b7b\u4ea1|\u8eab\u4ea1|\u62a2\u6551|\u6025\u6551|\u4e0d\u6cbb)"
    r"|(?:\u8d5b\u540e|\u8d5b\u4e2d|\u5b8c\u8d5b\u540e|\u51b2\u7ebf\u540e|\u8fd0\u52a8[\u4e2d\u540e\u65f6]|\u8dd1\u6b65[\u4e2d\u540e\u65f6]|\u5065\u8eab[\u4e2d\u540e\u65f6]|"
    r"\u6253\u7403[\u4e2d\u540e\u65f6]|\u9a91\u884c[\u4e2d\u540e\u65f6]|\u6e38\u6cf3[\u4e2d\u540e\u65f6]).{0,12}"
    r"(?:\u6b7b\u4ea1|\u79bb\u4e16|\u8eab\u4ea1|\u5012\u5730|\u6655\u5012|\u660f\u53a5|\u6655\u53a5)"
)
_PROMOTION_TERMS = (
    "\u4e49\u8bca\u6d3b\u52a8",
    "\u6d3b\u52a8\u9884\u544a",
    "\u6d3b\u52a8\u901a\u77e5",
    "\u62db\u8058",
    "\u5f00\u5e55\u5f0f",
    "\u6388\u724c\u4eea\u5f0f",
    "\u7b7e\u7ea6\u4eea\u5f0f",
    "\u8868\u5f70\u5927\u4f1a",
    "\u5b66\u672f\u4f1a\u8bae",
)
_FIELDS = (
    ("\u91c7\u96c6\u65e5\u671f", 1),
    ("\u53d1\u5e03\u65e5\u671f", 1),
    ("\u4fe1\u606f\u6765\u6e90", 1),
    ("\u6765\u6e90\u94fe\u63a5", 1),
    ("\u5185\u5bb9\u6458\u5f55", 1),
    ("\u521d\u7b5b\u63d0\u793a", 1),
    ("\u5ba1\u6838\u72b6\u6001", 3),
    ("\u6dd8\u6c70\u539f\u56e0", 1),
    ("\u6392\u5e8f\u5206\u6570", 2),
)


def _headline_body(title: str) -> str:
    # Google News appends a publisher suffix, and the same story may have
    # separate mobile and desktop URLs.
    return title.rsplit(" - ", 1)[0]


def _headline_key(title: str) -> str:
    return re.sub(r"[\W_]+", "", _headline_body(title)).casefold()


def _sports_acute_event(title: str) -> bool:
    """An exercise-related review lead, not a diagnosis of cardiac death."""
    return (
        any(term in title for term in _SPORTS_CONTEXT_TERMS)
        and not any(term in title for term in _SPORTS_OTHER_CAUSES)
        and bool(_SPORTS_ACUTE_EVENT.search(title))
    )


def _review_hint(article: dict) -> str:
    hint = (
        "Publisher article search excerpt; follows the source without"
        " independent fact-checking"
    )
    title = _headline_body(str(article.get("title") or ""))
    if _sports_acute_event(title) and not any(
        term.casefold() in title.casefold() for term in _TITLE_TERMS
    ):
        hint += (
            "; acute exercise-related event awaiting human screening; cau"
            "se unconfirmed; do not infer myocardial infarction or cardia"
            "c sudden death"
        )
    return hint


def _topic_score(article: dict) -> int:
    title = _headline_body(str(article.get("title") or ""))
    if any(term in title for term in _PROMOTION_TERMS):
        return -100
    if any(
        term in title
        for term in _PRIMARY_TERMS
        if term not in ("\u5fc3\u810f", "\u5fc3\u8840\u7ba1")
    ):
        return 12
    if "\u731d\u6b7b" in title:
        return 12
    if any(term in title for term in _SECONDARY_TERMS):
        return 2
    if _sports_acute_event(title):
        return 8
    if "\u5fc3\u810f" in title or "\u5fc3\u8840\u7ba1" in title:
        return 8
    if any(term in title for term in _BRAIN_TERMS):
        return 4
    return 0


def _authority_score(article: dict) -> int:
    return int(article.get("_source_priority") or 0)


def _is_wechat_article(article: dict) -> bool:
    return article_url_is_wechat(str(article.get("url") or ""))


def _similar_story(title: str, prior_tokens: list[frozenset[str]]) -> bool:
    tokens = _story_title_tokens(_headline_body(title))
    if len(tokens) < 3:
        return False
    for old in prior_tokens:
        if len(old) < 3:
            continue
        shared = tokens & old
        overlap = len(shared) / len(tokens | old)
        if overlap >= 0.65:
            return True
        shared_numbers = {
            part for part in shared if part.isdecimal() and len(part) >= 2
        }
        # A longer rewrite can dilute Jaccard overlap while retaining the same
        # event's age/count anchors and half of the shorter headline.
        if (
            len(shared_numbers) >= 2
            and len(shared) >= 8
            and len(shared) / min(len(tokens), len(old)) >= 0.5
        ):
            return True
        if (
            overlap >= 0.4
            and len(shared) >= 5
            and any(part.isdecimal() and len(part) >= 2 for part in shared)
        ):
            return True
    return False


def _deduplicate_candidates(articles: list[dict]) -> list[dict]:
    """Keep the strongest publisher copy before applying topic priorities."""
    ordered = sorted(
        articles,
        key=lambda article: (
            _authority_score(article),
            _is_wechat_article(article),
            float(article.get("preference_score") or 0),
            str(article.get("published_at") or ""),
        ),
        reverse=True,
    )
    seen_keys: set[str] = set()
    seen_tokens: list[frozenset[str]] = []
    kept = []
    for article in ordered:
        title = str(article.get("title") or "")
        key = _headline_key(title)
        if key in seen_keys or _similar_story(title, seen_tokens):
            continue
        kept.append(article)
        seen_keys.add(key)
        seen_tokens.append(_story_title_tokens(_headline_body(title)))
    return kept


def _eligible(article: dict, now: datetime, lookback_days: int) -> bool:
    title = _headline_body(str(article.get("title") or ""))
    url = str(article.get("url") or "")
    parsed = urlsplit(url)
    if not title or parsed.scheme != "https" or not parsed.hostname:
        return False
    if not (
        any(term.casefold() in title.casefold() for term in _TITLE_TERMS)
        or _sports_acute_event(title)
    ):
        return False
    if _topic_score(article) < 0:
        return False
    try:
        published = datetime.fromisoformat(
            str(article.get("published_at") or "").replace("Z", "+00:00")
        )
    except ValueError:
        return False
    published = published.replace(tzinfo=published.tzinfo or UTC).astimezone(UTC)
    return now - timedelta(days=lookback_days) <= published <= now + timedelta(hours=1)


def _publication_day(article: dict) -> str:
    published = datetime.fromisoformat(
        str(article["published_at"]).replace("Z", "+00:00")
    )
    return (
        published.replace(tzinfo=published.tzinfo or UTC)
        .astimezone(ZoneInfo("Asia/Shanghai"))
        .date()
        .isoformat()
    )


def _token(client: httpx.Client) -> str:
    base = os.environ.get("FEISHU_BASE_URL", "https://open.feishu.cn").rstrip("/")
    response = _request_with_retry(
        client,
        "POST",
        f"{base}/open-apis/auth/v3/tenant_access_token/internal",
        json={
            "app_id": os.environ["FEISHU_APP_ID"],
            "app_secret": os.environ["FEISHU_APP_SECRET"],
        },
    ).json()
    if response.get("code") != 0:
        raise RuntimeError(f"Feishu token error: {response.get('msg')}")
    return str(response["tenant_access_token"])


def _api(client: httpx.Client, headers: dict, method: str, path: str, **kwargs) -> dict:
    base = os.environ.get("FEISHU_BASE_URL", "https://open.feishu.cn").rstrip("/")
    data = _request_with_retry(
        client, method, f"{base}/open-apis{path}", headers=headers, **kwargs
    ).json()
    if data.get("code") != 0:
        raise RuntimeError(f"Feishu {method} {path}: {data.get('msg')}")
    return data.get("data") or {}


def _records(client: httpx.Client, headers: dict, path: str) -> list[dict]:
    rows: list[dict] = []
    page_token = ""
    while True:
        params = {"page_size": 100}
        if page_token:
            params["page_token"] = page_token
        data = _api(client, headers, "GET", path, params=params)
        rows.extend(data.get("items") or [])
        if not data.get("has_more"):
            return rows
        page_token = str(data["page_token"])


def _ensure_fields(client: httpx.Client, headers: dict, table_path: str) -> None:
    path = f"{table_path}/fields"
    fields = _records(client, headers, path)
    existing = {str(item.get("field_name")) for item in fields}
    for name, kind in _FIELDS:
        if name not in existing:
            _api(
                client,
                headers,
                "POST",
                path,
                json={"field_name": name, "type": kind},
            )


def _review_feedback(rows: list[dict], store) -> tuple[set[str], int]:
    if callable(getattr(store, "set_setting", None)):
        store.set_setting(
            FEEDBACK_KEY, json.dumps(feedback_profile(rows), ensure_ascii=False)
        )
    seen = set()
    ratings = []
    for row in rows:
        fields = row.get("fields") or {}
        url = str(fields.get("\u6765\u6e90\u94fe\u63a5") or "").strip()
        day = str(fields.get("\u91c7\u96c6\u65e5\u671f") or "")
        if url and day:
            seen.add(f"{day}|{url}")
        status = str(fields.get("\u5ba1\u6838\u72b6\u6001") or "")
        if (
            url
            and status in ("\u5165\u9009", "\u6dd8\u6c70")
            and store.has_article(url)
        ):
            ratings.append((url, 5 if status == "\u5165\u9009" else 1))
    return seen, store.import_ratings_pairs(ratings)


def _existing_leads(rows: list[dict]) -> tuple[set[str], set[str]]:
    urls = set()
    headlines = set()
    for row in rows:
        fields = row.get("fields") or {}
        url = str(fields.get("\u6765\u6e90\u94fe\u63a5") or "").strip()
        title = str(fields.get("\u6587\u672c") or "").strip()
        if url:
            urls.add(url)
        if title and fields.get("\u91c7\u96c6\u65e5\u671f"):
            headlines.add(_headline_key(title))
    return urls, headlines


def run_review_queue(
    config_path: str | None = None,
    *,
    target: int = 100,
    lookback_days: int | None = None,
    start_account: int | None = None,
) -> dict:
    """Load the account catalog, sync labels, then append new review leads."""
    config = load_config(config_path)
    if config.health_review.desktop_only:
        raise DesktopWorkflowOnlyError(DESKTOP_WORKFLOW_MESSAGE)
    if not config.wechat_sources.enabled:
        raise ValueError("The review queue requires an enabled WeChat account catalog")
    settings = config.wechat_sources
    if lookback_days is not None:
        settings = settings.model_copy(update={"lookback_days": lookback_days})
        if not 1 <= lookback_days <= 90:
            raise ValueError("lookback_days must be between 1 and 90")
    if not 1 <= target <= 100:
        raise ValueError("target must be between 1 and 100")
    catalog = load_wechat_catalog(settings.catalog_path)
    app_token = os.environ.get("FEISHU_BITABLE_APP_TOKEN", "").strip()
    table_id = os.environ.get("FEISHU_REVIEW_TABLE_ID", "").strip()
    if not app_token or not table_id:
        raise RuntimeError(
            "Configure FEISHU_BITABLE_APP_TOKEN and FEISHU_REVIEW_TABLE_ID"
        )
    table_path = f"/bitable/v1/apps/{app_token}/tables/{table_id}"

    store = ContentStore()
    try:
        config = apply_db_settings(config, store)
        sources = SourceRegistry(store)
        sources.seed_from_config(config)
        with httpx.Client(timeout=30) as client:
            headers = {"Authorization": f"Bearer {_token(client)}"}
            _ensure_fields(client, headers, table_path)
            old_rows = _records(client, headers, f"{table_path}/records")
            _seen, learned = _review_feedback(old_rows, store)
            now = datetime.now(UTC)
            day = now.astimezone(
                ZoneInfo(str(config.schedule.get("timezone") or "Pacific/Auckland"))
            ).date()
            todays_rows = [
                row.get("fields") or {}
                for row in old_rows
                if (row.get("fields") or {}).get("\u91c7\u96c6\u65e5\u671f")
                == day.isoformat()
                and article_url_is_wechat(
                    str((row.get("fields") or {}).get("\u6765\u6e90\u94fe\u63a5") or "")
                )
            ]
            today_count = len(todays_rows)
            result = {
                "date": day.isoformat(),
                "count": today_count,
                "added": 0,
                "learned": learned,
                "target": target,
                "catalog_accounts": len(catalog.active_accounts()),
                "lookback_days": settings.lookback_days,
            }
            batch_key = None
            if settings.sequential_batches:
                accounts, batch_key = review_batch(
                    catalog, settings.max_accounts_per_run, day, store, table_path
                )
            else:
                accounts = select_accounts(catalog, settings.max_accounts_per_run, day)
            state_key, scan = load_scan_state(
                store,
                table_path,
                day,
                str(config.schedule.get("timezone") or "Pacific/Auckland"),
                accounts,
                settings,
                start_account=start_account,
            )
            resume_cursor = scan.cursor
            if today_count >= target and scan.cursor == len(accounts):
                return {**result, "status": "completed", "scan_complete": True}
            logger.info(
                "WeChat scan resumes at account %d/%d; %d cached leads",
                scan.cursor + 1,
                len(accounts),
                len(scan.articles),
            )

            def checkpoint(account, articles, error, blocked):
                scan.remember(articles)
                if not blocked:
                    scan.cursor += 1
                    scan.search_positions.pop(account.id, None)
                    if batch_key:
                        advance_batch(store, batch_key, account, catalog)
                sources.record_health(
                    account.search_url,
                    status="error" if error else "ok",
                    error=error,
                    item_count=len(articles),
                )
                store.set_setting(state_key, scan.model_dump_json())

            def page_checkpoint(account, articles, position):
                scan.remember(articles)
                scan.search_positions[account.id] = dict(position)
                store.set_setting(state_key, scan.model_dump_json())

            with WechatCollector(
                accounts[scan.cursor :],
                settings,
                account_offset=scan.cursor,
                search_date=scan.keyword_date,
                cached_articles=list(scan.articles.values()),
                search_positions=scan.search_positions,
                on_page=page_checkpoint,
                on_account=checkpoint,
            ) as collector:
                collected, health = collector.collect_all_with_health()
                blocked_reason = getattr(collector, "blocked_reason", None)
                verification_url = getattr(collector, "verification_url", None)
                coverage = getattr(collector, "coverage", [])
            scan.remember(collected)
            store.set_setting(state_key, scan.model_dump_json())
            collected = list(scan.articles.values())
            store.deduplicate(collected)
            candidates = [
                article
                for article in collected
                if _is_wechat_article(article)
                and _eligible(article, now, settings.lookback_days)
                and published_time(article) >= publication_cutoff(now, settings)
            ]
            relevance = config.relevance
            preferences = PreferenceEngine(
                store,
                min_ratings=relevance.min_ratings_for_learning,
                tfidf_weight=relevance.tfidf_preference_weight,
                category_weight=relevance.category_preference_weight,
                source_weight=relevance.source_preference_weight,
                decay_half_life_days=relevance.rating_decay_half_life_days,
                implicit_signal_weight=relevance.implicit_signal_weight,
                topic_synonyms=relevance.topic_synonyms,
            )
            ranked = preferences.rank_articles(
                candidates,
                keyword_high=set(relevance.initial_keywords.get("high", [])),
                keyword_medium=set(relevance.initial_keywords.get("medium", [])),
                keyword_negative=set(relevance.disliked_keywords),
            )
            ranked = _deduplicate_candidates(ranked)
            profile = feedback_profile(old_rows)
            for article in ranked:
                adjustment, matches = feedback_adjustment(article, profile)
                article["feedback_rules"] = matches
                article["review_score"] = (
                    float(article.get("preference_score") or 0)
                    + _topic_score(article)
                    + _authority_score(article)
                    + adjustment
                )
            ranked.sort(
                key=lambda article: (
                    published_time(article)
                    >= now - timedelta(days=settings.recent_days),
                    _topic_score(article) != 2,
                    float(article["review_score"]),
                    str(article.get("published_at") or ""),
                ),
                reverse=True,
            )
            seen_urls, seen_titles = _existing_leads(old_rows)
            seen_story_tokens = [
                _story_title_tokens(
                    _headline_body(
                        str((row.get("fields") or {}).get("\u6587\u672c") or "")
                    )
                )
                for row in old_rows
                if (row.get("fields") or {}).get("\u91c7\u96c6\u65e5\u671f")
            ]
            secondary_count = sum(
                _topic_score({"title": str(row.get("\u6587\u672c") or "")}) == 2
                for row in todays_rows
            )
            added = 0
            audit = []
            for article in ranked:
                if today_count + added >= target:
                    break
                url = str(article["url"])
                title = str(article["title"])
                headline_key = _headline_key(title)
                reason = ""
                if (
                    url in seen_urls
                    or headline_key in seen_titles
                    or _similar_story(title, seen_story_tokens)
                ):
                    reason = "previously_collected_story"
                elif _topic_score(article) == 2:
                    fraction = settings.hypertension_max_fraction
                    non_secondary = today_count + added - secondary_count
                    limit = (
                        target
                        if fraction == 1
                        else int(non_secondary * fraction / (1 - fraction))
                    )
                    if secondary_count >= min(limit, int(target * fraction)):
                        reason = "risk_factor_quota"
                audit.append(
                    {
                        "title": title,
                        "url": url,
                        "published_at": article.get("published_at") or "",
                        "status": "rejected" if reason else "ready",
                        "reason": reason or "account_search_candidate",
                    }
                )
                if reason:
                    continue
                fields = {
                    "\u6587\u672c": re.sub(r"\s+", " ", title).strip()[:250],
                    "\u91c7\u96c6\u65e5\u671f": day.isoformat(),
                    "\u53d1\u5e03\u65e5\u671f": _publication_day(article),
                    "\u4fe1\u606f\u6765\u6e90": str(article.get("source") or "")[:150],
                    "\u6765\u6e90\u94fe\u63a5": url,
                    "\u5185\u5bb9\u6458\u5f55": re.sub(
                        r"\s+", " ", str(article.get("content") or "")
                    ).strip()[:250],
                    "\u521d\u7b5b\u63d0\u793a": _review_hint(article)
                    + (
                        "; Human feedback match: "
                        + ", ".join(article["feedback_rules"])
                        if article["feedback_rules"]
                        else ""
                    ),
                    "\u5ba1\u6838\u72b6\u6001": "\u5f85\u5ba1",
                    "\u6392\u5e8f\u5206\u6570": round(
                        float(article["review_score"]), 2
                    ),
                }
                _api(
                    client,
                    headers,
                    "POST",
                    f"{table_path}/records",
                    json={"fields": fields},
                )
                seen_urls.add(url)
                seen_titles.add(headline_key)
                seen_story_tokens.append(_story_title_tokens(_headline_body(title)))
                secondary_count += int(_topic_score(article) == 2)
                added += 1
            store.save_candidate_audit(
                {
                    "items": audit,
                    "counts": {
                        "ready": sum(row["status"] == "ready" for row in audit),
                        "rejected": sum(row["status"] == "rejected" for row in audit),
                    },
                    "flow": {
                        "collected": len(collected),
                        "unique_urls": len({article["url"] for article in collected}),
                        "age_window": len(candidates),
                        "automatically_selected": added,
                        "source_catalog": len(catalog.active_accounts()),
                        "sources_checked": len(health),
                        "accounts_completed": scan.cursor,
                    },
                }
            )
            return {
                **result,
                "status": (
                    "blocked"
                    if blocked_reason
                    else "completed"
                    if today_count + added >= target
                    else "partial"
                ),
                "blocked_reason": blocked_reason,
                "verification_url": verification_url,
                "resumed_from": resume_cursor + 1,
                "accounts_completed": scan.cursor,
                "next_account": (
                    scan.cursor + 1 if scan.cursor < len(accounts) else None
                ),
                "accounts_selected": len(accounts),
                "search_positions": scan.search_positions,
                "search_coverage": coverage,
                "coverage_limited": any(
                    item["page_limit_reached"] or item.get("early_stop_reason")
                    for item in coverage
                ),
                "stale_page_skips": sum(
                    item.get("early_stop_reason") == "consecutive_stale_pages"
                    for item in coverage
                ),
                "coverage_note": (
                    "Search-index results only; not proof of complete 7-day coverage."
                ),
                "scan_complete": scan.cursor == len(accounts) and not blocked_reason,
                "count": today_count + added,
                "added": added,
                "eligible": len(candidates),
                "sources_checked": len(health),
                "source_errors": sum(bool(error) for _url, error, _count in health),
            }
    finally:
        store.close()
