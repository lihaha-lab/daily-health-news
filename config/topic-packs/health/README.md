# Health Topic Pack

Run this edition from the Windows workbench. `health_review.desktop_only` disables the Docker administration and CLI entry points for new collection and briefing execution. The workbench discovers articles through global WeChat keyword search, then applies the [screening rules](SCREENING_RULES.md) and latest human decisions from Feishu.

`wechat_news_sources_cn.yaml` retains publisher identity and historical verification data. Administrators can inspect the catalog or run `condenseit sources-check`. New selections must be checked against the original article, actual publisher, and publication date.

- Append new articles to the daily-news table using the automatic-selection status.
- Read the review table for human decisions and deduplication.
- Prepare five-article Xiumi drafts, save and verify them, then assign their issue.

External table, field, and account names are compatibility data represented with ASCII Unicode escapes. Documentation and comments remain English.

See the [desktop workflow](../../../docs/health-desktop-workflow.md).
