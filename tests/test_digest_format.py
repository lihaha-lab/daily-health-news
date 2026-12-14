from condenseit.digest.format import build_digest_markdown


def test_digest_is_compact_and_keeps_links_out() -> None:
    md = build_digest_markdown(
        {
            "Cardiovascular health": [
                {
                    "title": "Heart health news",
                    "url": "https://example.com/article",
                    "published_at": "2026-09-24T01:00:00Z",
                    "summary": "A short summary for ordinary readers.",
                    "source": "Local news",
                    "tldr": "Must not appear in the briefing",
                    "relevance_to_you": "Also omitted",
                },
            ],
        },
        title="Daily Public Health Briefing",
    )
    assert md.startswith("# Daily Public Health Briefing\n\n")
    assert "### 2026-09-24 | Heart health news" in md
    assert "**Source:** Local news" in md
    assert "**Summary:** A short summary for ordinary readers." in md
    assert "https://example.com/article" not in md
    assert "Must not appear in the briefing" not in md
    assert "Also omitted" not in md


def test_digest_shows_empty_state() -> None:
    md = build_digest_markdown({}, title="Daily Briefing")
    assert "No eligible news for this topic today." in md
