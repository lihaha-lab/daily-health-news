from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from condenseit.collectors.google_news import GoogleNewsCollector
from condenseit.config import GoogleNewsSearchConfig


def _response(
    url: str, status: int, *, headers: dict[str, str] | None = None
) -> httpx.Response:
    request = httpx.Request("GET", url)
    return httpx.Response(
        status,
        headers=headers,
        text="<html><body>source article body</body></html>",
        request=request,
    )


def test_google_news_item_uses_allowlisted_publisher_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = GoogleNewsCollector.__new__(GoogleNewsCollector)
    collector._client = SimpleNamespace(get=lambda url, **_kwargs: _response(url, 200))
    monkeypatch.setattr(
        "condenseit.collectors.google_news.gnewsdecoder",
        lambda *_args, **_kwargs: {
            "success": True,
            "decoded_url": "https://www.cdc.gov/healthy-living/story.html",
        },
    )
    monkeypatch.setattr(
        "condenseit.collectors.google_news.trafilatura.extract",
        lambda *_args, **_kwargs: "Publisher article text",
    )
    cfg = GoogleNewsSearchConfig(
        query="site:cdc.gov healthy living",
        publisher="CDC",
        publisher_domains=["cdc.gov"],
        publication_mode="direct",
    )
    entry = {"summary": "RSS summary", "published": datetime.now(UTC).isoformat()}

    result = collector._fetch_verified_article(
        "https://news.google.com/rss/articles/item",
        cfg,
        entry,
    )

    assert result == (
        "https://www.cdc.gov/healthy-living/story.html",
        "Publisher article text",
    )


def test_google_news_item_rejects_unapproved_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = GoogleNewsCollector.__new__(GoogleNewsCollector)
    calls: list[str] = []

    def get(url: str, **_kwargs: object) -> httpx.Response:
        calls.append(url)
        return _response(url, 302, headers={"location": "https://example.com/story"})

    collector._client = SimpleNamespace(get=get)
    monkeypatch.setattr(
        "condenseit.collectors.google_news.gnewsdecoder",
        lambda *_args, **_kwargs: {
            "success": True,
            "decoded_url": "https://example.com/story",
        },
    )
    cfg = GoogleNewsSearchConfig(
        query="health",
        publisher_domains=["cdc.gov"],
        publication_mode="direct",
    )

    result = collector._fetch_verified_article(
        "https://news.google.com/rss/articles/item",
        cfg,
        {"summary": "Unverified summary"},
    )

    assert result is None
    assert calls == []


def test_google_news_extracts_gbk_publisher_text_from_response_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://local.example.cn/story"
    body = (
        '<html><head><meta charset="gbk"></head><body><article>'
        + (
            "\u9ad8\u8840\u538b\u60a3\u8005\u5e94\u6309\u533b\u5631\u7ba1"
            "\u7406\u8840\u538b\uff0c\u5173\u6ce8\u5fc3\u8111\u8840\u7ba1"
            "\u5065\u5eb7\u3002"
        )
        * 8
        + "</article></body></html>"
    ).encode("gbk")
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        content=body,
        request=httpx.Request("GET", url),
    )
    collector = GoogleNewsCollector.__new__(GoogleNewsCollector)
    collector._client = SimpleNamespace(get=lambda *_args, **_kwargs: response)
    monkeypatch.setattr(
        "condenseit.collectors.google_news.gnewsdecoder",
        lambda *_args, **_kwargs: {"success": True, "decoded_url": url},
    )
    cfg = GoogleNewsSearchConfig(
        query="\u9ad8\u8840\u538b",
        publisher_domains=["example.cn"],
        publication_mode="direct",
    )

    result = collector._fetch_verified_article(url, cfg, {"summary": ""})

    assert result is not None
    assert "\u9ad8\u8840\u538b" in result[1]
    assert "\ufffd" not in result[1]
