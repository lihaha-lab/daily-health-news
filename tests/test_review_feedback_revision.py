"""Regression cases from the user's 2026-10-29 manual review."""

from condenseit.services.review_policy import feedback_adjustment, feedback_profile


def row(title, status, reason="", **fields):
    return {
        "fields": {
            "\u6587\u672c": title,
            "\u5ba1\u6838\u72b6\u6001": status,
            "\u6dd8\u6c70\u539f\u56e0": reason,
            **fields,
        }
    }


def test_new_reasons_activate_without_banning_selected_risk_articles():
    profile = feedback_profile(
        [
            row(
                "\u88c5\u4e86\u652f\u67b6\u8fd8\u80fd\u65c5\u884c\u5417",
                "\u6dd8\u6c70",
                "\u652f\u67b6\u7cfb\u5217\u4e0e\u4e1a\u52a1\u65e0\u5173",
            ),
            row(
                "24\u5c81\u7f51\u7ea2\u4f4e\u94be\u731d\u6b7b",
                "\u6dd8\u6c70",
                "\u996e\u98df\u4e60\u60ef\u4e0e\u4e1a\u52a1\u65e0\u5173",
            ),
            row(
                "\u6668\u8dd1\u5012\u5730\uff0c\u5973\u6559\u5e08\u65bd\u6551",
                "\u6dd8\u6c70",
                "AED\u76f8\u5173",
            ),
            row(
                "\u6210\u672c30\u5143\u53566000\u5143",
                "\u6dd8\u6c70",
                "\u8f9f\u8c23\u7cfb\u5217 \u4e0d\u9002\u5408\u5c55\u793a",
            ),
            row(
                "\u5fc3\u6897\u540e\u79d1\u5b66\u996e\u6c34 - \u533b\u9662\u5b98\u7f51",
                "\u5165\u9009",
            ),
        ]
    )
    for title in (
        "\u5fc3\u810f\u652f\u67b6\u672f\u540e\u6307\u5357",
        "\u4f4e\u94be\u4e3a\u4f55\u81f4\u547d",
        "AED\u6559\u79d1\u4e66\u5f0f\u6551\u63f4",
        "\u4fdd\u5065\u54c1\u8bc8\u9a97",
    ):
        assert feedback_adjustment({"title": title}, profile)[0] < 0
    for title in (
        "\u6ce1\u811a\u65f6\u80f8\u95f7\u9700\u8b66\u60d5",
        "\u534a\u9a6c\u5b8c\u8d5b\u524d\u7a81\u7136\u5012\u5730",
        "\u8840\u8102\u62a5\u544a\u4e2d\u7684\u98ce\u9669",
    ):
        assert feedback_adjustment({"title": title}, profile)[0] == 0
    # Incidental mentions must not turn a risk-awareness story into a stent topic.
    assert (
        feedback_adjustment(
            {
                "title": "\u5e74\u8f7b\u4eba\u5fc3\u6897\u9884\u8b66",
                "content": "\u5c31\u533b\u540e\u653e\u7f6e\u652f\u67b6",
            },
            profile,
        )[0]
        == 0
    )


def test_latest_explicit_label_wins_over_category_penalties():
    rows = [
        row("AED\u4e13\u9898", "\u6dd8\u6c70", "AED\u76f8\u5173"),
        row(
            "\u8fd0\u52a8\u4e2d\u5012\u5730\u83b7\u6551",
            "\u5165\u9009",
            "\u642d\u914d\u4ea7\u54c1\u53d1\u5e03",
            **{"\u5185\u5bb9\u6458\u5f55": "\u73b0\u573a\u4f7f\u7528AED"},
        ),
    ]
    profile = feedback_profile(rows)
    score, rules = feedback_adjustment(
        {"title": "\u8fd0\u52a8\u4e2d\u5012\u5730\u83b7\u6551", "content": "AED"},
        profile,
    )
    assert score > 0 and rules == ["reviewed_selected"]
    rows[1]["fields"]["\u5ba1\u6838\u72b6\u6001"] = "\u6dd8\u6c70"
    assert (
        feedback_adjustment(
            {"title": "\u8fd0\u52a8\u4e2d\u5012\u5730\u83b7\u6551"},
            feedback_profile(rows),
        )[0]
        < 0
    )
    rows[1]["fields"]["\u5ba1\u6838\u72b6\u6001"] = "\u5f85\u5ba1"
    assert (
        feedback_adjustment(
            {"title": "\u8fd0\u52a8\u4e2d\u5012\u5730\u83b7\u6551"},
            feedback_profile(rows),
        )[0]
        == 0
    )


def test_blank_reason_and_selected_notes_do_not_create_negative_rules():
    profile = feedback_profile(
        [
            row(
                "\u666e\u901a\u5efa\u8bae\u7532",
                "\u6dd8\u6c70",
                "\u53ea\u662f\u666e\u901a\u7684\u5efa\u8bae",
            ),
            row("\u75c5\u4f8b\u4e59", "\u6dd8\u6c70"),
            row(
                "\u75c5\u4f8b\u4e19",
                "\u5165\u9009",
                "\u652f\u67b6\u7cfb\u5217\u7528\u4e8e\u5bf9\u7167",
                **{"\u6765\u6e90\u94fe\u63a5": "https://example.org/a"},
            ),
            row("\u65e7\u6761\u76ee", "\u5f85\u5ba1", "AED\u76f8\u5173"),
        ]
    )
    assert profile["active_rules"] == []
    assert len(profile["samples"]) == 3
    assert profile["samples"][2]["url"] == "https://example.org/a"
    assert (
        feedback_adjustment({"title": "\u666e\u901a\u5efa\u8bae\u7532"}, profile)[0] < 0
    )
    assert (
        feedback_adjustment(
            {"title": "\u53e6\u4e00\u7bc7\u8fd0\u52a8\u5efa\u8bae"}, profile
        )[0]
        == 0
    )


def test_conflicting_samples_do_not_choose_a_label_arbitrarily():
    profile = feedback_profile(
        [
            row("\u540c\u4e00\u75c5\u4f8b\uff01", "\u5165\u9009"),
            row("\u540c\u4e00\u75c5\u4f8b - \u67d0\u5a92\u4f53", "\u6dd8\u6c70"),
        ]
    )
    assert feedback_adjustment({"title": "\u540c\u4e00\u75c5\u4f8b"}, profile) == (
        0,
        ["conflicting_review_labels"],
    )


def test_geography_and_diet_are_not_blanket_rejections():
    profile = feedback_profile(
        [
            row(
                "\u4e0a\u6d77\u5730\u533a\u60a3\u75c5\u8c03\u67e5",
                "\u6dd8\u6c70",
                "\u5730\u533a\u6027\u7d20\u6750\uff0c\u5730\u533a\u8981\u6c42\u662f\u5168\u4e2d\u56fd\u6216\u8005\u5e7f\u4e1c\u3001\u6df1\u5733",
            ),
            row(
                "\u4f4e\u94be\u4e13\u9898",
                "\u6dd8\u6c70",
                "\u996e\u98df\u4e60\u60ef\u4e0e\u4e1a\u52a1\u65e0\u5173",
            ),
            row(
                "\u4e0a\u6d77\u7537\u5b50\u9a7e\u9a76\u65f6\u7a81\u53d1\u5c0f\u4e2d\u98ce",
                "\u5165\u9009",
            ),
        ]
    )
    assert (
        feedback_adjustment(
            {"title": "\u676d\u5dde\u5973\u5b50\u80f8\u95f7\u540e\u5c31\u533b"}, profile
        )[0]
        == 0
    )
    assert (
        feedback_adjustment(
            {"title": "\u9ad8\u8840\u8102\u75c5\u4f8b\u4e0e\u996e\u98df\u98ce\u9669"},
            profile,
        )[0]
        == 0
    )
