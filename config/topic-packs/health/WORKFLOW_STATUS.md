# Health workflow status

The health edition uses one WeChat account catalog:
`wechat_news_sources_cn.yaml`. The imported seed contains 540 records and
539 distinct enabled identities after merging the repeated Fuwai entry.
Six sports/running accounts have since been added, for 546 records and 545 identities.

## Current behavior

- Both the review queue and future digest collection read the same catalog.
- Account metadata is loaded as data. Verification status is not a selection gate.
- Public article searches match the configured account name or alias.
- Only HTTPS WeChat article links are accepted. Search URLs are not article URLs.
- Articles must fall within two calendar months; the most recent seven days rank first.
- Manual runs select at most 50 identities, with persistent sequential batches.
- Each configured keyword is searched over at most 10 pages, stopping on empty results.
- Page-limit coverage is reported; search-index coverage is not guaranteed complete.
- Scheduling and digest generation are disabled by the manual-only health profile.
- Sports accounts can set `search_keywords` in the same catalog. They still use
  the shared pagination and date limits; every configured term is searched.
- Requests are spaced by at least 6 seconds. A challenge stops the batch and is
  reported as `blocked`, not as a completed full-catalog scan.
- Each finished account and discovered candidate is checkpointed in SQLite.
  A blocked account stays pending; rerunning resumes it with the same query
  position and retains quota-deferred leads. `verification_url` exposes the
  actual challenge page, and `next_account` reports the saved position.
- The collector preserves search excerpts; it does not fetch article bodies or
  independently fact-check the content. Rate limits and challenges stop discovery.
- Ranking learns the previous Feishu labels. Heart conditions outrank risk-factor
  articles, and the configured auxiliary quota limits hypertension/lipid stories.
- Acute exercise-related collapse or death can enter human review even without
  explicit cardiac terms. An unclear cause stays unclear; known non-cardiac
  accidents do not qualify through this extension. Ordinary sports news is excluded.
- Duplicate headlines and similar titles keep the higher-priority catalog source.
- Review mode writes only the human-screening table, never a digest.
- The source registry mirrors the file; stale legacy sources are disabled.
- The health website lists, source matrix and website fallback switch are removed.
  Generic collectors remain available to other topic packs.

## Inspectable entry points

- Edit accounts: `config/topic-packs/health/wechat_news_sources_cn.yaml`.
- Edit query terms, lookback, account limit, request spacing and quota: `config.yaml`.
- Validate configuration without network: `condenseit sources-check`.
- Inspect current sources: `/admin/sources`.
- Inspect selection audit: `/admin/health-review`.
- Manually run the queue: `condenseit review-run --target 100` (50 accounts, up to 100 leads).
- Inspect run logs: `/admin/logs`.
- Credentials stay in `.env`.

## Remaining limits

The health profile stops a keyword after two consecutive entirely old result
pages (`stale_pages_before_skip: 2`). Unknown/recent dates reset the streak;
the count survives verification pauses. Old article links are never opened.
Because results are relevance-ranked, this time-saving rule can miss recent
articles ranked later, and the run reports early stopping as limited coverage.

A seed list does not guarantee every account is indexed or accessible.
The public search service may rate-limit collection or return no matches.
Search-generated article links may expire; no permanent-link claim is made.
Title similarity cannot establish that two differently described events are
identical. No exhaustive fact checking or event identity extraction is implemented.
The human reviewer decides what to select; no target count is fabricated.
