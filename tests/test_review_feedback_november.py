"""Regression checks for November's reviewed editorial preferences."""

from condenseit.services.review_policy import feedback_adjustment, feedback_profile


def sample(title, status, reason=""):
    return {"fields": {"文本": title, "审核状态": status, "淘汰原因": reason}}


def test_new_reasons_rank_related_headlines_lower_but_preserve_case_focus():
    profile = feedback_profile(
        [
            sample("某暖医事件", "淘汰", "不要这种急救成功的新闻"),
            sample("某中风文章", "淘汰", "这是脑中风，跟业务无关"),
            sample("某血压文章", "淘汰", "主要是血压的"),
            sample("某研究", "淘汰", "讲的是恢复实验 太专业性了"),
        ]
    )
    cases = {
        "暖医瞬间：运动中倒地，护士挽回生命": "rescue_success_focus",
        "年轻人脑卒中风险": "brain_focus",
        "降压方法介绍": "hypertension_focus",
        "术后康复与心肌纤维化": "clinical_followup_focus",
    }
    for title, rule in cases.items():
        score, matches = feedback_adjustment({"title": title}, profile)
        assert score < 0 and rule in matches
    score, matches = feedback_adjustment(
        {
            "title": "常德马拉松选手突发疾病离世",
            "content": "现场有急救；既往病史可能涉及高血压，未披露死因。",
        },
        profile,
    )
    assert (score, matches) == (0, [])


def test_approved_rescue_and_hypertension_case_override_general_penalties():
    profile = feedback_profile(
        [
            sample("拒绝一则急救稿", "淘汰", "不要这种急救成功的新闻"),
            sample("拒绝一则血压稿", "淘汰", "这是高血压的"),
            sample("高血压患者运动中倒地，医生挽回生命", "入选"),
        ]
    )
    assert feedback_adjustment(
        {"title": "高血压患者运动中倒地，医生挽回生命"}, profile
    ) == (8, ["reviewed_selected"])


def test_link_age_quality_and_product_notes_do_not_invent_topic_bans():
    profile = feedback_profile(
        [
            sample("旧报道", "淘汰", "太早之前的新闻了，时效性不行"),
            sample("死链接", "淘汰", "没链接"),
            sample("泛泛文章", "淘汰", "太泛了"),
            sample("状态备注矛盾", "淘汰", "搭配 护心包和预适应训练仪发布"),
        ]
    )
    assert profile["active_rules"] == []
    assert feedback_adjustment({"title": "本周运动后心梗病例"}, profile) == (0, [])
    assert feedback_adjustment({"title": "状态备注矛盾"}, profile) == (
        -8,
        ["reviewed_rejected"],
    )


def test_clearing_latest_label_removes_rule_activation():
    rows = [sample("卒中条目", "淘汰", "这是脑卒中，无关")]
    assert "brain_focus" in feedback_profile(rows)["active_rules"]
    rows[0]["fields"]["审核状态"] = "待审"
    assert feedback_profile(rows) == {"samples": [], "active_rules": []}
