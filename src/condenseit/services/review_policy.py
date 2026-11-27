"""Transparent, local policies for the manually reviewed WeChat queue."""

import calendar
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

FEEDBACK_KEY = "wechat_review_feedback"
REASON_RULES = {
    "tutorial": (("方法指导", "操作教程"), ("测血压", "测量方法", "正确方法")),
    "sensational": (("猎奇",), ("报警", "抢救室", "想抽烟", "想吸烟")),
    "social": (("社会新闻",), ("改嫁", "婆婆", "撑起", "七口之家")),
    "infrastructure": (
        ("aed新闻", "aed相关", "aed和业务无关", "设施建设"),
        ("AED", "配置", "征求意见"),
    ),
    "off_topic": (("小肠健康",), ("小肠", "人体最长器官")),
    "announcement": (("活动预告",), ("活动预告", "会客室", "即将举办")),
}

# These rules inspect the headline, not incidental mentions in a long article.
# Reasons such as “普通建议” and “质量不高” have no reliable keyword equivalent;
# keep those decisions as examples instead of inventing blanket topic bans.
HEADLINE_REASON_RULES = {
    "stent_focus": (("支架系列",), ("支架",)),
    "diet_focus": (
        ("饮食习惯与业务无关", "引导使用低钠盐"),
        ("缺钾", "低钾", "低钠盐"),
    ),
    "debunking_focus": (
        ("辟谣系列",),
        ("辟谣", "骗局", "诈骗", "成本30元"),
    ),
    "clinical_detail": (
        ("专业医疗解决方案", "超声类检测"),
        ("超声", "核磁", "介入治疗", "冠心病需要分而治之"),
    ),
    "academic_focus": (
        ("过于学术", "过于专业"),
        ("随访研究", "荟萃分析", "jama"),
    ),
    "institutional_news": (
        ("歌功颂德", "科普活动的新闻", "纯新闻"),
        ("当选", "义诊活动", "主题宣传活动", "认证现场核查", "项目公告", "磋商公告"),
    ),
}

# 2026-11-12 feedback: topic preferences only, never medical classifications.
# Explicit approvals below still take precedence over these ranking penalties.
HEADLINE_REASON_RULES.update(
    {
        "rescue_success_focus": (
            ("不要这种急救成功",),
            ("暖医瞬间", "教科书式急救", "接力救援", "挽回生命", "抢回生命"),
        ),
        "brain_focus": (
            ("这是脑中风", "这是脑卒中", "这是脑相关", "这是脑出血", "这是眼中风"),
            ("脑卒中", "脑中风", "脑梗", "脑出血", "眼中风"),
        ),
        "hypertension_focus": (
            ("不要血压", "不要高血压", "主要是血压", "这是高血压"),
            ("高血压", "降压", "稳住血压", "血压忽高忽低"),
        ),
        "clinical_followup_focus": (
            ("恢复实验", "医学用药提醒"),
            ("心肌纤维化", "术后康复", "出院后擅自停药"),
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
        status = str(fields.get("审核状态") or "").strip()
        if status not in ("入选", "淘汰"):
            continue
        reason = str(fields.get("淘汰原因") or "").strip()
        samples.append(
            {
                "record_id": row.get("record_id", ""),
                "title": str(fields.get("文本") or ""),
                "status": status,
                "reason": reason,
                "url": str(fields.get("来源链接") or ""),
                "source": str(fields.get("信息来源") or ""),
                "excerpt": str(fields.get("内容摘录") or ""),
            }
        )
        if status == "淘汰" and reason:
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
        selected = "入选" in labels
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
