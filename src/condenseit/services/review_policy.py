"""Transparent, local policies for the manually reviewed WeChat queue."""

import calendar
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

FEEDBACK_KEY = "wechat_review_feedback"
REASON_RULES = {
    "tutorial": (
        ("\u65b9\u6cd5\u6307\u5bfc", "\u64cd\u4f5c\u6559\u7a0b"),
        ("\u6d4b\u8840\u538b", "\u6d4b\u91cf\u65b9\u6cd5", "\u6b63\u786e\u65b9\u6cd5"),
    ),
    "sensational": (
        ("\u730e\u5947",),
        (
            "\u62a5\u8b66",
            "\u62a2\u6551\u5ba4",
            "\u60f3\u62bd\u70df",
            "\u60f3\u5438\u70df",
        ),
    ),
    "social": (
        ("\u793e\u4f1a\u65b0\u95fb",),
        ("\u6539\u5ac1", "\u5a46\u5a46", "\u6491\u8d77", "\u4e03\u53e3\u4e4b\u5bb6"),
    ),
    "infrastructure": (
        (
            "aed\u65b0\u95fb",
            "aed\u76f8\u5173",
            "aed\u548c\u4e1a\u52a1\u65e0\u5173",
            "\u8bbe\u65bd\u5efa\u8bbe",
        ),
        ("AED", "\u914d\u7f6e", "\u5f81\u6c42\u610f\u89c1"),
    ),
    "off_topic": (
        ("\u5c0f\u80a0\u5065\u5eb7",),
        ("\u5c0f\u80a0", "\u4eba\u4f53\u6700\u957f\u5668\u5b98"),
    ),
    "announcement": (
        ("\u6d3b\u52a8\u9884\u544a",),
        ("\u6d3b\u52a8\u9884\u544a", "\u4f1a\u5ba2\u5ba4", "\u5373\u5c06\u4e3e\u529e"),
    ),
}

# These rules inspect the headline, not incidental mentions in a long article.
# Reasons such as "general advice" and "low quality" have no reliable keyword
# equivalent;
# keep those decisions as examples instead of inventing blanket topic bans.
HEADLINE_REASON_RULES = {
    "stent_focus": (("\u652f\u67b6\u7cfb\u5217",), ("\u652f\u67b6",)),
    "diet_focus": (
        (
            "\u996e\u98df\u4e60\u60ef\u4e0e\u4e1a\u52a1\u65e0\u5173",
            "\u5f15\u5bfc\u4f7f\u7528\u4f4e\u94a0\u76d0",
        ),
        ("\u7f3a\u94be", "\u4f4e\u94be", "\u4f4e\u94a0\u76d0"),
    ),
    "debunking_focus": (
        ("\u8f9f\u8c23\u7cfb\u5217",),
        ("\u8f9f\u8c23", "\u9a97\u5c40", "\u8bc8\u9a97", "\u6210\u672c30\u5143"),
    ),
    "clinical_detail": (
        (
            "\u4e13\u4e1a\u533b\u7597\u89e3\u51b3\u65b9\u6848",
            "\u8d85\u58f0\u7c7b\u68c0\u6d4b",
        ),
        (
            "\u8d85\u58f0",
            "\u6838\u78c1",
            "\u4ecb\u5165\u6cbb\u7597",
            "\u51a0\u5fc3\u75c5\u9700\u8981\u5206\u800c\u6cbb\u4e4b",
        ),
    ),
    "academic_focus": (
        ("\u8fc7\u4e8e\u5b66\u672f", "\u8fc7\u4e8e\u4e13\u4e1a"),
        ("\u968f\u8bbf\u7814\u7a76", "\u835f\u8403\u5206\u6790", "jama"),
    ),
    "institutional_news": (
        (
            "\u6b4c\u529f\u9882\u5fb7",
            "\u79d1\u666e\u6d3b\u52a8\u7684\u65b0\u95fb",
            "\u7eaf\u65b0\u95fb",
        ),
        (
            "\u5f53\u9009",
            "\u4e49\u8bca\u6d3b\u52a8",
            "\u4e3b\u9898\u5ba3\u4f20\u6d3b\u52a8",
            "\u8ba4\u8bc1\u73b0\u573a\u6838\u67e5",
            "\u9879\u76ee\u516c\u544a",
            "\u78cb\u5546\u516c\u544a",
        ),
    ),
}

# 2026-11-12 feedback: topic preferences only, never medical classifications.
# Explicit approvals below still take precedence over these ranking penalties.
HEADLINE_REASON_RULES.update(
    {
        "rescue_success_focus": (
            ("\u4e0d\u8981\u8fd9\u79cd\u6025\u6551\u6210\u529f",),
            (
                "\u6696\u533b\u77ac\u95f4",
                "\u6559\u79d1\u4e66\u5f0f\u6025\u6551",
                "\u63a5\u529b\u6551\u63f4",
                "\u633d\u56de\u751f\u547d",
                "\u62a2\u56de\u751f\u547d",
            ),
        ),
        "brain_focus": (
            (
                "\u8fd9\u662f\u8111\u4e2d\u98ce",
                "\u8fd9\u662f\u8111\u5352\u4e2d",
                "\u8fd9\u662f\u8111\u76f8\u5173",
                "\u8fd9\u662f\u8111\u51fa\u8840",
                "\u8fd9\u662f\u773c\u4e2d\u98ce",
            ),
            (
                "\u8111\u5352\u4e2d",
                "\u8111\u4e2d\u98ce",
                "\u8111\u6897",
                "\u8111\u51fa\u8840",
                "\u773c\u4e2d\u98ce",
            ),
        ),
        "hypertension_focus": (
            (
                "\u4e0d\u8981\u8840\u538b",
                "\u4e0d\u8981\u9ad8\u8840\u538b",
                "\u4e3b\u8981\u662f\u8840\u538b",
                "\u8fd9\u662f\u9ad8\u8840\u538b",
            ),
            (
                "\u9ad8\u8840\u538b",
                "\u964d\u538b",
                "\u7a33\u4f4f\u8840\u538b",
                "\u8840\u538b\u5ffd\u9ad8\u5ffd\u4f4e",
            ),
        ),
        "clinical_followup_focus": (
            ("\u6062\u590d\u5b9e\u9a8c", "\u533b\u5b66\u7528\u836f\u63d0\u9192"),
            (
                "\u5fc3\u808c\u7ea4\u7ef4\u5316",
                "\u672f\u540e\u5eb7\u590d",
                "\u51fa\u9662\u540e\u64c5\u81ea\u505c\u836f",
            ),
        ),
    }
)


def _headline_key(title):
    """Match a reviewed headline across punctuation and publisher suffixes."""
    headline = str(title or "").split(" - ", 1)[0].casefold()
    return re.sub(r"[\W_]+", "", headline)


def publication_cutoff(now, settings, timezone="Pacific/Auckland"):
    cutoff = now - timedelta(days=settings.lookback_days)
    if settings.lookback_months:
        local = now.astimezone(ZoneInfo(timezone))
        month_index = local.year * 12 + local.month - 1 - settings.lookback_months
        year, month = divmod(month_index, 12)
        month += 1
        day = min(local.day, calendar.monthrange(year, month)[1])
        calendar_cutoff = local.replace(
            year=year, month=month, day=day, hour=0, minute=0, second=0, microsecond=0
        ).astimezone(UTC)
        cutoff = max(cutoff, calendar_cutoff)
    return cutoff


def published_time(article):
    value = datetime.fromisoformat(str(article["published_at"]).replace("Z", "+00:00"))
    return value.replace(tzinfo=value.tzinfo or UTC).astimezone(UTC)


def feedback_profile(rows):
    """Rebuild from explicit labels; changed/cleared labels never stay stale."""
    samples = []
    active_rules = set()
    for row in rows:
        fields = row.get("fields") or {}
        status = str(fields.get("\u5ba1\u6838\u72b6\u6001") or "").strip()
        if status not in ("\u5165\u9009", "\u6dd8\u6c70"):
            continue
        reason = str(fields.get("\u6dd8\u6c70\u539f\u56e0") or "").strip()
        samples.append(
            {
                "record_id": row.get("record_id", ""),
                "title": str(fields.get("\u6587\u672c") or ""),
                "status": status,
                "reason": reason,
                "url": str(fields.get("\u6765\u6e90\u94fe\u63a5") or ""),
                "source": str(fields.get("\u4fe1\u606f\u6765\u6e90") or ""),
                "excerpt": str(fields.get("\u5185\u5bb9\u6458\u5f55") or ""),
            }
        )
        if status == "\u6dd8\u6c70" and reason:
            for name, (reason_terms, _terms) in (
                REASON_RULES | HEADLINE_REASON_RULES
            ).items():
                if any(term.casefold() in reason.casefold() for term in reason_terms):
                    active_rules.add(name)
    return {"samples": samples, "active_rules": sorted(active_rules)}


def feedback_adjustment(article, profile):
    """Explicit examples take precedence; reason rules only adjust ranking.

    No hard rejection, medical conclusion or product recommendation is inferred
    from a review label. Opposing labels for the same headline stay neutral.
    """
    key = _headline_key(article.get("title"))
    labels = {
        sample["status"]
        for sample in profile.get("samples", [])
        if key and _headline_key(sample.get("title")) == key
    }
    if len(labels) == 1:
        selected = "\u5165\u9009" in labels
        return (8 if selected else -8), [
            "reviewed_selected" if selected else "reviewed_rejected"
        ]
    if labels:
        return 0, ["conflicting_review_labels"]

    text = str(article.get("title") or "") + " " + str(article.get("content") or "")
    headline = str(article.get("title") or "").casefold()
    matches = [
        name
        for name in profile.get("active_rules", [])
        if name in REASON_RULES
        and any(term.casefold() in text.casefold() for term in REASON_RULES[name][1])
    ]
    matches.extend(
        name
        for name in profile.get("active_rules", [])
        if name in HEADLINE_REASON_RULES
        and any(term.casefold() in headline for term in HEADLINE_REASON_RULES[name][1])
    )
    return -4 * len(matches), matches


def review_batch(catalog, limit, day, store, destination):
    """Freeze today's batch; advance the cursor only after an account finishes."""
    accounts = catalog.active_accounts()
    key = "wechat_review_batch:" + hashlib.sha256(destination.encode()).hexdigest()[:16]
    try:
        state = json.loads(store.get_setting(key, "{}"))
    except (ValueError, TypeError):
        state = {}
    by_id = {account.id: account for account in accounts}
    if (
        state.get("day") == day.isoformat()
        and all(item in by_id for item in state.get("ids", []))
        and state.get("ids")
    ):
        return [by_id[item] for item in state["ids"]], key
    start = next(
        (i for i, account in enumerate(accounts) if account.id == state.get("next_id")),
        0,
    )
    selected = (accounts[start:] + accounts[:start])[:limit]
    store.set_setting(
        key,
        json.dumps(
            {
                "day": day.isoformat(),
                "ids": [account.id for account in selected],
                "next_id": accounts[start].id if accounts else "",
            }
        ),
    )
    return selected, key


def advance_batch(store, key, account, catalog):
    accounts = catalog.active_accounts()
    index = next(i for i, item in enumerate(accounts) if item.id == account.id)
    state = json.loads(store.get_setting(key, "{}"))
    state["next_id"] = accounts[(index + 1) % len(accounts)].id
    store.set_setting(key, json.dumps(state))
