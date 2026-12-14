"""Discover account articles from public search metadata, without fetching bodies.

Search excerpts remain excerpts. Account identity and article date determine
eligibility; this collector does not independently assess medical claims.
"""

import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlencode, urljoin, urlsplit

import httpx
from lxml import html

from condenseit.config import WechatSourcesConfig
from condenseit.fetch_headers import digest_fetch_headers
from condenseit.store.database import ContentStore
from condenseit.store.wechat_catalog import WechatAccount, article_url_is_wechat

logger = logging.getLogger(__name__)
_SEARCH_ORIGIN = "https://weixin.sogou.com"


class SearchBlockedError(RuntimeError):
    def __init__(self, message: str, verification_url: str | None = None):
        super().__init__(message)
        self.verification_url = verification_url


def _identity_key(value: str) -> str:
    return re.sub(r"[\W_]+", "", value).casefold()


def account_matches(account: WechatAccount, publisher: str) -> bool:
    names = [account.name, *account.aliases]
    if account.wechat_id:
        names.append(account.wechat_id)
    return _identity_key(publisher) in {_identity_key(name) for name in names}


def build_search_url(account: WechatAccount, keyword: str, page: int = 1) -> str:
    return (
        _SEARCH_ORIGIN
        + "/weixin?"
        + urlencode({"type": 2, "query": f'"{account.name}" {keyword}', "page": page})
    )


def _item_publication_time(item) -> datetime | None:
    timestamps = re.findall(
        r"timeConvert\(['\"](\d+)['\"]\)", html.tostring(item, encoding="unicode")
    )
    if not timestamps:
        return None
    try:
        return datetime.fromtimestamp(int(timestamps[0]), UTC)
    except (ValueError, OverflowError, OSError):
        return None


def search_page_is_stale(body: str, cutoff: datetime) -> bool:
    """Only fully dated, entirely old pages count toward early stopping."""
    if not body.strip():
        return False
    items = html.fromstring(body).xpath("//ul[contains(@class, 'news-list')]/li")
    return bool(items) and all(
        (published := _item_publication_time(item)) is not None and published < cutoff
        for item in items
    )


def parse_search_results(body: str, account: WechatAccount) -> list[dict]:
    if not body.strip():
        return []
    document = html.fromstring(body)
    rows = []
    for item in document.xpath("//ul[contains(@class, 'news-list')]/li"):
        links = item.xpath(".//h3/a")
        names = item.xpath(".//span[contains(@class, 'all-time-y2')]")
        if not links or not names:
            continue
        publisher = names[0].text_content().strip()
        if not account_matches(account, publisher):
            continue
        published = _item_publication_time(item)
        if published is None:
            continue
        excerpts = item.xpath(".//p[contains(@class, 'txt-info')]")
        rows.append(
            {
                "title": links[0].text_content().strip(),
                "content": excerpts[0].text_content().strip() if excerpts else "",
                "source": account.name,
                "_source_id": account.id,
                "_source_priority": account.authority_score,
                "_source_region": account.province,
                "_source_category": account.category,
                "category": "Cardiovascular publisher candidate",
                "published_at": published.isoformat(),
                "discovery_url": urljoin(_SEARCH_ORIGIN, links[0].get("href") or ""),
                "_content_origin": "search_excerpt",
            }
        )
    return rows


class WechatCollector:
    def __init__(
        self,
        accounts: list[WechatAccount],
        config: WechatSourcesConfig,
        *,
        account_offset: int = 0,
        search_date: date | None = None,
        cached_articles: list[dict] | None = None,
        search_positions: dict[str, dict[str, int]] | None = None,
        on_page: Callable[[WechatAccount, list[dict], dict[str, int]], None]
        | None = None,
        on_account: Callable[[WechatAccount, list[dict], str | None, bool], None]
        | None = None,
    ) -> None:
        self.accounts = accounts
        self.config = config
        self.account_offset = account_offset
        self.search_date = search_date
        self.on_account = on_account
        self.on_page = on_page
        self.search_positions = {
            key: dict(value) for key, value in (search_positions or {}).items()
        }
        self._known_articles = {
            self._article_key(article) for article in (cached_articles or [])
        }
        self._next_request_at = 0.0
        self.blocked_reason: str | None = None
        self.verification_url: str | None = None
        self.coverage: list[dict] = []
        self._client = httpx.Client(
            timeout=httpx.Timeout(12, connect=5),
            follow_redirects=False,
            headers=digest_fetch_headers(),
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self._client.close()

    @staticmethod
    def _article_key(article: dict) -> tuple[str, str, str]:
        return (
            str(article.get("source") or ""),
            str(article.get("title") or "").strip(),
            str(article.get("published_at") or ""),
        )

    def _get_search_page(self, url: str) -> httpx.Response:
        for _ in range(4):
            if urlsplit(url).hostname != "weixin.sogou.com":
                raise ValueError("Discovery redirects must stay on the search service")
            delay = self._next_request_at - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._next_request_at = (
                time.monotonic() + self.config.request_interval_seconds
            )
            response = self._client.get(url)
            if response.status_code in (403, 429):
                raise SearchBlockedError(
                    "Search service rate limit or access restriction", str(response.url)
                )
            if response.is_redirect:
                url = urljoin(url, response.headers.get("location") or "")
                if article_url_is_wechat(url):
                    return response
                continue
            response.raise_for_status()
            if any(
                marker in response.text
                for marker in (
                    "\u8bf7\u8f93\u5165\u9a8c\u8bc1\u7801",
                    "\u8bbf\u95ee\u8fc7\u4e8e\u9891\u7e41",
                    "antispider",
                )
            ):
                raise SearchBlockedError(
                    "Search service requested verification", str(response.url)
                )
            return response
        raise ValueError("Too many discovery redirects")

    def _article_link(self, discovery_url: str) -> str | None:
        if article_url_is_wechat(discovery_url):
            return discovery_url
        response = self._get_search_page(discovery_url)
        location = urljoin(str(response.url), response.headers.get("location") or "")
        if article_url_is_wechat(location):
            return location
        # The normal search redirect page assembles a URL from literal strings.
        # Read those literals without evaluating page JavaScript or visiting it.
        parts = re.findall(r"url\s*\+=\s*'([^']*)'", response.text)
        resolved = "".join(parts).replace("@", "")
        return resolved if article_url_is_wechat(resolved) else None

    def collect_all_with_health(
        self,
    ) -> tuple[list[dict], list[tuple[str, str | None, int]]]:
        articles: dict[str, dict] = {}
        health = []
        self.blocked_reason = None
        self.verification_url = None
        now = datetime.now(UTC)
        search_date = self.search_date or now.date()
        from condenseit.services.review_policy import publication_cutoff

        cutoff = publication_cutoff(now, self.config)
        self.coverage = []
        for index, account in enumerate(self.accounts):
            count = 0
            error = None
            account_articles: dict[str, dict] = {}
            keywords = account.search_keywords or self.config.keywords
            keyword = keywords[
                (search_date.toordinal() + self.account_offset + index) % len(keywords)
            ]
            try:
                search_keywords = (
                    keywords if self.config.search_all_keywords else [keyword]
                )
                position = self.search_positions.get(account.id, {})
                resume_keyword = max(0, position.get("keyword", 0))
                resume_page = max(1, position.get("page", 1))
                for keyword_index, keyword in enumerate(search_keywords):
                    if keyword_index < resume_keyword:
                        continue
                    first_page = resume_page if keyword_index == resume_keyword else 1
                    stale_pages = (
                        max(0, position.get("stale_pages", 0))
                        if keyword_index == resume_keyword
                        else 0
                    )
                    for page in range(first_page, self.config.pages_per_account + 1):
                        logger.info(
                            "WeChat %s: keyword %d/%d, page %d/%d",
                            account.name,
                            keyword_index + 1,
                            len(search_keywords),
                            page,
                            self.config.pages_per_account,
                        )
                        self._collect_search_page(
                            account,
                            keyword,
                            page,
                            cutoff,
                            now,
                            articles,
                            account_articles,
                        )
                        stale_pages = (
                            stale_pages + 1 if self.coverage[-1]["old_only"] else 0
                        )
                        stale_limit = self.config.stale_pages_before_skip
                        skip_old = stale_limit > 0 and stale_pages >= stale_limit
                        if skip_old:
                            self.coverage[-1]["early_stop_reason"] = (
                                "consecutive_stale_pages"
                            )
                            logger.info(
                                "WeChat %s: skipping keyword %s "
                                "after %d entirely old pages",
                                account.name,
                                keyword,
                                stale_pages,
                            )
                        finished = (
                            self.coverage[-1]["empty"]
                            or page == self.config.pages_per_account
                            or skip_old
                        )
                        next_position = {
                            "keyword": keyword_index + 1 if finished else keyword_index,
                            "page": 1 if finished else page + 1,
                        }
                        if stale_limit and not finished:
                            next_position["stale_pages"] = stale_pages
                        self.search_positions[account.id] = next_position
                        if self.on_page:
                            self.on_page(
                                account, list(account_articles.values()), next_position
                            )
                        if finished:
                            break
                count = len(account_articles)
            except SearchBlockedError as exc:
                count = len(account_articles)
                self.blocked_reason = str(exc)
                self.verification_url = exc.verification_url
                health.append((account.search_url, str(exc), count))
                if self.on_account:
                    self.on_account(
                        account, list(account_articles.values()), str(exc), True
                    )
                break
            except (httpx.HTTPError, ValueError) as exc:
                error = type(exc).__name__
                count = len(account_articles)
                logger.warning("WeChat source %s failed: %s", account.name, error)
            health.append((account.search_url, error, count))
            if self.on_account:
                self.on_account(account, list(account_articles.values()), error, False)
        return list(articles.values()), health

    def _collect_search_page(
        self, account, keyword, page, cutoff, now, articles, account_articles
    ):
        response = self._get_search_page(build_search_url(account, keyword, page))
        rows = parse_search_results(response.text, account)
        empty = not response.text.strip() or not html.fromstring(response.text).xpath(
            "//ul[contains(@class, 'news-list')]/li"
        )
        self.coverage.append(
            {
                "account": account.id,
                "keyword": keyword,
                "page": page,
                "empty": empty,
                "old_only": search_page_is_stale(response.text, cutoff),
                "page_limit_reached": not empty
                and page == self.config.pages_per_account,
            }
        )
        for row in rows:
            published = datetime.fromisoformat(row["published_at"])
            if not cutoff <= published <= now + timedelta(hours=1):
                continue
            article_key = self._article_key(row)
            if article_key in self._known_articles:
                continue
            original = self._article_link(row.pop("discovery_url"))
            if not original:
                continue
            row.update(
                url=original,
                content_hash=ContentStore.content_hash(row["content"] or row["title"]),
                collected_at=now.isoformat(),
            )
            articles[original] = row
            account_articles[original] = row
            self._known_articles.add(article_key)
