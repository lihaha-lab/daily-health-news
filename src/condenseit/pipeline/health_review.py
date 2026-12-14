"""Conservative, inspectable gates for the mainland health edition.

These checks identify evidence gaps; they do not certify medical facts. A
person's reported death or collapse remains a review lead, not publishable
evidence, until a human checks the original source and diagnosis.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from condenseit.config import (
    HealthReviewConfig,
)

_EVENT_CLUES = (
    "\u7a81\u53d1\u75be\u75c5",
    "\u7a81\u7136\u5012\u5730",
    "\u7a81\u7136\u6655\u5012",
    "\u62a2\u6551\u65e0\u6548",
    "\u56e0\u75c5\u53bb\u4e16",
    "\u7a81\u7136\u79bb\u4e16",
    "\u56e0\u516c\u6b89\u804c",
    "\u4e0d\u5e78\u53bb\u4e16",
    "\u82f1\u5e74\u65e9\u901d",
)
_PERSON_EVENT_WORDS = (
    *_EVENT_CLUES,
    "\u731d\u6b7b",
    "\u53bb\u4e16",
    "\u6b7b\u4ea1",
    "\u6b89\u804c",
    "\u5012\u5730",
    "\u62a2\u6551",
)
_PERSON_WORDS = (
    "\u5c81",
    "\u7537\u5b50",
    "\u5973\u5b50",
    "\u5c45\u6c11",
    "\u6c11\u8b66",
    "\u8f85\u8b66",
    "\u5e72\u90e8",
    "\u6559\u5e08",
    "\u533b\u751f",
    "\u6d88\u9632\u5458",
    "\u516c\u52a1\u5458",
    "\u4ea4\u8b66",
    "\u62a4\u58eb",
    "\u6559\u6388",
    "\u6f14\u5458",
    "\u6b4c\u624b",
    "\u4f01\u4e1a\u5bb6",
    "\u4f01\u4e1a\u8d1f\u8d23\u4eba",
    "\u5de5\u4f5c\u4eba\u5458",
)
_SENSITIVE_CLAIMS = (
    "\u5fc3\u6897",
    "\u5fc3\u808c\u6897\u6b7b",
    "\u5fc3\u810f\u9aa4\u505c",
    "\u5fc3\u6e90\u6027\u731d\u6b7b",
    "\u8111\u6897",
    "\u8111\u51fa\u8840",
    "\u8111\u5352\u4e2d",
    "\u5352\u4e2d",
    "\u731d\u6b7b",
    "\u6b7b\u4ea1",
    "\u53bb\u4e16",
)


def _published_at(article: dict[str, Any]) -> datetime | None:
    raw = str(article.get("published_at") or "").strip()
    try:
        published = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return published.replace(tzinfo=published.tzinfo or UTC).astimezone(UTC)


def _source_text_before_disclaimer(content: str, markers: list[str]) -> str | None:
    positions = [content.index(marker) for marker in markers if marker in content]
    return content[: min(positions)].strip() if positions else None


def prior_digest_urls(
    digests: list[dict[str, Any]],
    *,
    timezone: str,
    now: datetime | None = None,
) -> set[str]:
    """Find URLs used on earlier local days, ignoring preview-only runs."""
    today = (now or datetime.now(UTC)).astimezone(ZoneInfo(timezone)).date()
    used: set[str] = set()
    for digest in digests:
        try:
            created = datetime.fromisoformat(
                str(digest.get("created_at") or "").replace("Z", "+00:00")
            )
            if (
                created.replace(tzinfo=created.tzinfo or UTC)
                .astimezone(ZoneInfo(timezone))
                .date()
                >= today
            ):
                continue
            stats = json.loads(str(digest.get("stats_json") or "{}"))
        except (ValueError, TypeError):
            continue
        if not isinstance(stats, dict) or stats.get("dry_run"):
            continue
        items = stats.get("digest_items")
        if isinstance(items, list):
            used.update(
                str(item.get("url") or "")
                for item in items
                if isinstance(item, dict) and item.get("url")
            )
    return used


def review_health_candidates(
    articles: list[dict[str, Any]],
    *,
    required_keywords: list[str],
    title_keywords: list[str],
    config: HealthReviewConfig,
    previously_used_urls: set[str] | None = None,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return publishable candidates and an audit row for every input item."""
    now = now or datetime.now(UTC)
    ready: list[dict[str, Any]] = []
    audit: list[dict[str, str]] = []
    for article in articles:
        title = str(article.get("title") or "")
        content = str(article.get("content") or article.get("description") or "")
        original = (title + " " + content[:500]).casefold()
        title_lower = title.casefold()
        host = urlsplit(str(article.get("url") or "")).hostname
        published = _published_at(article)
        body_lower = content[:500].casefold()
        title_signals = {
            word for word in required_keywords if word.casefold() in title_lower
        }
        body_signals = {
            word for word in required_keywords if word.casefold() in body_lower
        }
        title_topic = bool(title_signals) or any(
            word.casefold() in title_lower for word in title_keywords
        )
        body_topic = len(body_signals) >= 2
        person = any(word in title for word in _PERSON_WORDS)
        event = any(word in original for word in _PERSON_EVENT_WORDS)
        contributor_text = _source_text_before_disclaimer(
            content, config.contributor_markers
        )

        if not title or not host or urlsplit(str(article.get("url"))).scheme != "https":
            status, reason = "rejected", "missing_title_or_original_https_url"
        elif str(article.get("url")) in (previously_used_urls or set()):
            status, reason = "rejected", "used_in_previous_digest"
        elif config.require_publication_date and published is None:
            status, reason = "review", "publication_date_unconfirmed"
        elif published is not None and published > now + timedelta(hours=1):
            status, reason = "review", "publication_date_in_future"
        elif content.count("\ufffd") >= 5:
            status, reason = "review", "corrupted_source_text"
        elif (
            contributor_text is not None
            and len(contributor_text) < config.minimum_source_text_chars
        ):
            status, reason = "review", "contributor_content_requires_attribution_review"
        elif not title_topic and person and event:
            status, reason = "review", "event_lead_without_confirmed_diagnosis"
        elif not title_topic and body_topic:
            status, reason = "review", "cardiovascular_terms_only_in_body"
        elif not title_topic:
            status, reason = "rejected", "not_cardiovascular"
        elif any(phrase in title for phrase in config.caution_title_phrases):
            status, reason = "review", "sensational_headline_requires_review"
        elif config.hold_person_events and person and event:
            status, reason = "review", "person_event_requires_source_and_cause_review"
        elif len(content.strip()) < config.minimum_source_text_chars:
            status, reason = "review", "insufficient_original_article_text"
        else:
            status, reason = "ready", "topic_and_source_metadata_present"
            ready.append(article)

        audit.append(
            {
                "url": str(article.get("url") or ""),
                "title": title,
                "published_at": str(article.get("published_at") or ""),
                "status": status,
                "reason": reason,
            }
        )
    return ready, audit


def select_recent_articles(
    ranked: list[dict[str, Any]],
    config: HealthReviewConfig,
    *,
    max_articles: int,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Use 24h news first, then 48h and 72h only if needed."""
    now = now or datetime.now(UTC)
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    target = min(config.target_articles, max_articles)
    newest_first = sorted(
        ranked,
        key=lambda article: _published_at(article) or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )
    for hours in config.selection_windows_hours:
        cutoff = now - timedelta(hours=hours)
        for article in newest_first:
            url = str(article.get("url") or "")
            published = _published_at(article)
            if url in seen or published is None or published < cutoff:
                continue
            selected.append(article)
            seen.add(url)
            if len(selected) >= target:
                return selected
    return selected


def generated_claim_issues(
    article: dict[str, Any], result: dict[str, Any]
) -> list[str]:
    """Flag conspicuous claims introduced by the model, not certify the rest."""
    original = (
        str(article.get("title") or "")
        + " "
        + str(article.get("content") or article.get("description") or "")
    )
    generated = " ".join(
        str(result.get(field) or "")
        for field in ("hook_title", "translated_title", "summary", "tldr")
    )
    issues = [
        f"unsupported_claim:{claim}"
        for claim in _SENSITIVE_CLAIMS
        if claim in generated and claim not in original
    ]
    for age in set(re.findall(r"\d{1,3}\u5c81", generated)):
        if age not in original:
            issues.append(f"unsupported_age:{age}")
    if "\u5bfc\u81f4" in generated and not any(
        word in original for word in ("\u5bfc\u81f4", "\u5f15\u8d77", "\u9020\u6210")
    ):
        issues.append("unsupported_causation")
    return issues
