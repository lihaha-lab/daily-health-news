"""Regression checks for November's reviewed editorial preferences."""

from condenseit.services.review_policy import feedback_adjustment, feedback_profile


def sample(title, status, reason=""):
    return {
        "fields": {
            "\u6587\u672c": title,
            "\u5ba1\u6838\u72b6\u6001": status,
            "\u6dd8\u6c70\u539f\u56e0": reason,
        }
    }


def test_new_reasons_rank_related_headlines_lower_but_preserve_case_focus():
    profile = feedback_profile(
        [
            sample(
                "\u67d0\u6696\u533b\u4e8b\u4ef6",
                "\u6dd8\u6c70",
                "\u4e0d\u8981\u8fd9\u79cd\u6025\u6551\u6210\u529f\u7684\u65b0\u95fb",
            ),
            sample(
                "\u67d0\u4e2d\u98ce\u6587\u7ae0",
                "\u6dd8\u6c70",
                "\u8fd9\u662f\u8111\u4e2d\u98ce\uff0c\u8ddf\u4e1a\u52a1\u65e0\u5173",
            ),
            sample(
                "\u67d0\u8840\u538b\u6587\u7ae0",
                "\u6dd8\u6c70",
                "\u4e3b\u8981\u662f\u8840\u538b\u7684",
            ),
            sample(
                "\u67d0\u7814\u7a76",
                "\u6dd8\u6c70",
                (
                    "\u8bb2\u7684\u662f\u6062\u590d\u5b9e\u9a8c \u592a\u4e13"
                    "\u4e1a\u6027\u4e86"
                ),
            ),
        ]
    )
    cases = {
        (
            "\u6696\u533b\u77ac\u95f4\uff1a\u8fd0\u52a8\u4e2d\u5012\u5730"
            "\uff0c\u62a4\u58eb\u633d\u56de\u751f\u547d"
        ): "rescue_success_focus",
        "\u5e74\u8f7b\u4eba\u8111\u5352\u4e2d\u98ce\u9669": "brain_focus",
        "\u964d\u538b\u65b9\u6cd5\u4ecb\u7ecd": "hypertension_focus",
        (
            "\u672f\u540e\u5eb7\u590d\u4e0e\u5fc3\u808c\u7ea4\u7ef4\u5316"
        ): "clinical_followup_focus",
    }
    for title, rule in cases.items():
        score, matches = feedback_adjustment({"title": title}, profile)
        assert score < 0 and rule in matches
    score, matches = feedback_adjustment(
        {
            "title": (
                "\u5e38\u5fb7\u9a6c\u62c9\u677e\u9009\u624b\u7a81\u53d1\u75be"
                "\u75c5\u79bb\u4e16"
            ),
            "content": (
                "\u73b0\u573a\u6709\u6025\u6551\uff1b\u65e2\u5f80\u75c5\u53f2"
                "\u53ef\u80fd\u6d89\u53ca\u9ad8\u8840\u538b\uff0c\u672a\u62ab"
                "\u9732\u6b7b\u56e0\u3002"
            ),
        },
        profile,
    )
    assert (score, matches) == (0, [])


def test_approved_rescue_and_hypertension_case_override_general_penalties():
    profile = feedback_profile(
        [
            sample(
                "\u62d2\u7edd\u4e00\u5219\u6025\u6551\u7a3f",
                "\u6dd8\u6c70",
                "\u4e0d\u8981\u8fd9\u79cd\u6025\u6551\u6210\u529f\u7684\u65b0\u95fb",
            ),
            sample(
                "\u62d2\u7edd\u4e00\u5219\u8840\u538b\u7a3f",
                "\u6dd8\u6c70",
                "\u8fd9\u662f\u9ad8\u8840\u538b\u7684",
            ),
            sample(
                "\u9ad8\u8840\u538b\u60a3\u8005\u8fd0\u52a8\u4e2d\u5012\u5730\uff0c\u533b\u751f\u633d\u56de\u751f\u547d",
                "\u5165\u9009",
            ),
        ]
    )
    assert feedback_adjustment(
        {
            "title": (
                "\u9ad8\u8840\u538b\u60a3\u8005\u8fd0\u52a8\u4e2d\u5012\u5730"
                "\uff0c\u533b\u751f\u633d\u56de\u751f\u547d"
            )
        },
        profile,
    ) == (8, ["reviewed_selected"])


def test_link_age_quality_and_product_notes_do_not_invent_topic_bans():
    profile = feedback_profile(
        [
            sample(
                "\u65e7\u62a5\u9053",
                "\u6dd8\u6c70",
                "\u592a\u65e9\u4e4b\u524d\u7684\u65b0\u95fb\u4e86\uff0c\u65f6\u6548\u6027\u4e0d\u884c",
            ),
            sample("\u6b7b\u94fe\u63a5", "\u6dd8\u6c70", "\u6ca1\u94fe\u63a5"),
            sample("\u6cdb\u6cdb\u6587\u7ae0", "\u6dd8\u6c70", "\u592a\u6cdb\u4e86"),
            sample(
                "\u72b6\u6001\u5907\u6ce8\u77db\u76fe",
                "\u6dd8\u6c70",
                (
                    "\u642d\u914d \u62a4\u5fc3\u5305\u548c\u9884\u9002\u5e94"
                    "\u8bad\u7ec3\u4eea\u53d1\u5e03"
                ),
            ),
        ]
    )
    assert profile["active_rules"] == []
    assert feedback_adjustment(
        {"title": "\u672c\u5468\u8fd0\u52a8\u540e\u5fc3\u6897\u75c5\u4f8b"}, profile
    ) == (0, [])
    assert feedback_adjustment(
        {"title": "\u72b6\u6001\u5907\u6ce8\u77db\u76fe"}, profile
    ) == (
        -8,
        ["reviewed_rejected"],
    )


def test_clearing_latest_label_removes_rule_activation():
    rows = [
        sample(
            "\u5352\u4e2d\u6761\u76ee",
            "\u6dd8\u6c70",
            "\u8fd9\u662f\u8111\u5352\u4e2d\uff0c\u65e0\u5173",
        )
    ]
    assert "brain_focus" in feedback_profile(rows)["active_rules"]
    rows[0]["fields"]["\u5ba1\u6838\u72b6\u6001"] = "\u5f85\u5ba1"
    assert feedback_profile(rows) == {"samples": [], "active_rules": []}
