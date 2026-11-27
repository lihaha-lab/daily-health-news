"""Regression cases from the user's 2026-10-29 manual review."""

from condenseit.services.review_policy import feedback_adjustment, feedback_profile


def row(title, status, reason="", **fields):
    return {"fields": {"文本": title, "审核状态": status, "淘汰原因": reason, **fields}}


def test_new_reasons_activate_without_banning_selected_risk_articles():
    profile = feedback_profile(
        [
            row("装了支架还能旅行吗", "淘汰", "支架系列与业务无关"),
            row("24岁网红低钾猝死", "淘汰", "饮食习惯与业务无关"),
            row("晨跑倒地，女教师施救", "淘汰", "AED相关"),
            row("成本30元卖6000元", "淘汰", "辟谣系列 不适合展示"),
            row("心梗后科学饮水 - 医院官网", "入选"),
        ]
    )
    for title in ("心脏支架术后指南", "低钾为何致命", "AED教科书式救援", "保健品诈骗"):
        assert feedback_adjustment({"title": title}, profile)[0] < 0
    for title in ("泡脚时胸闷需警惕", "半马完赛前突然倒地", "血脂报告中的风险"):
        assert feedback_adjustment({"title": title}, profile)[0] == 0
    # Incidental mentions must not turn a risk-awareness story into a stent topic.
    assert (
        feedback_adjustment(
            {"title": "年轻人心梗预警", "content": "就医后放置支架"}, profile
        )[0]
        == 0
    )


def test_latest_explicit_label_wins_over_category_penalties():
    rows = [
        row("AED专题", "淘汰", "AED相关"),
        row("运动中倒地获救", "入选", "搭配产品发布", 内容摘录="现场使用AED"),
    ]
    profile = feedback_profile(rows)
    score, rules = feedback_adjustment(
        {"title": "运动中倒地获救", "content": "AED"}, profile
    )
    assert score > 0 and rules == ["reviewed_selected"]
    rows[1]["fields"]["审核状态"] = "淘汰"
    assert (
        feedback_adjustment({"title": "运动中倒地获救"}, feedback_profile(rows))[0] < 0
    )
    rows[1]["fields"]["审核状态"] = "待审"
    assert (
        feedback_adjustment({"title": "运动中倒地获救"}, feedback_profile(rows))[0] == 0
    )


def test_blank_reason_and_selected_notes_do_not_create_negative_rules():
    profile = feedback_profile(
        [
            row("普通建议甲", "淘汰", "只是普通的建议"),
            row("病例乙", "淘汰"),
            row("病例丙", "入选", "支架系列用于对照", 来源链接="https://example.org/a"),
            row("旧条目", "待审", "AED相关"),
        ]
    )
    assert profile["active_rules"] == []
    assert len(profile["samples"]) == 3
    assert profile["samples"][2]["url"] == "https://example.org/a"
    assert feedback_adjustment({"title": "普通建议甲"}, profile)[0] < 0
    assert feedback_adjustment({"title": "另一篇运动建议"}, profile)[0] == 0


def test_conflicting_samples_do_not_choose_a_label_arbitrarily():
    profile = feedback_profile(
        [row("同一病例！", "入选"), row("同一病例 - 某媒体", "淘汰")]
    )
    assert feedback_adjustment({"title": "同一病例"}, profile) == (
        0,
        ["conflicting_review_labels"],
    )


def test_geography_and_diet_are_not_blanket_rejections():
    profile = feedback_profile(
        [
            row(
                "上海地区患病调查", "淘汰", "地区性素材，地区要求是全中国或者广东、深圳"
            ),
            row("低钾专题", "淘汰", "饮食习惯与业务无关"),
            row("上海男子驾驶时突发小中风", "入选"),
        ]
    )
    assert feedback_adjustment({"title": "杭州女子胸闷后就医"}, profile)[0] == 0
    assert feedback_adjustment({"title": "高血脂病例与饮食风险"}, profile)[0] == 0
