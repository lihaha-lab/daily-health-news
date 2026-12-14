# Daily Health News

A Windows desktop workflow for reviewing WeChat originals, selecting news in Feishu, and preparing Xiumi drafts. The health edition focuses on heart and cerebrovascular health.

## Start

Install Node.js 24 and PowerShell 7, and sign in to the Codex desktop app and WeChat. Create a local `.env` in the repository root with the Feishu configuration, then double-click `workbench/open-workbench.cmd`. The default [workbench](http://127.0.0.1:8765/) runs locally.

1. **Collect news:** search WeChat articles from the global search box. Deduplicate against the latest human review in Feishu and append eligible records to the daily-news table with the automatic-selection status.
2. **Lay out drafts:** select five unassigned articles, check originals, images, and product links, save the Xiumi draft, and read it back before assigning its issue in Feishu.
3. **Review results:** check issue numbers, original links, images, and product cards. Submit supported individual repairs from the workbench.

Scheduling uses `Asia/Shanghai`. The five-hour and weekly quota floors control resumable work. See the [workbench guide](workbench/README.md), [desktop workflow](docs/health-desktop-workflow.md), and [screening rules](config/topic-packs/health/SCREENING_RULES.md).

## Historical review and other editions

The default health edition starts new collection and layout tasks only from the Windows workbench. The Docker interface remains available for historical review, source catalogs, and logs. Explicitly configured topic packs can use the original CondenseIt briefing features. See the [operations guide](docs/daily-health-news.md).

## Local data

Keep Feishu credentials, task state, receipts, and actual product assets on the local machine. This repository contains source code and configuration templates. Follow the [workbench guide](workbench/README.md) when migrating local material.

The [layout-tools archive](docs/health-layout-tools.md) describes helper scripts, formatting, offline checks, and the saved draft status. The continuous collection and layout task was stopped on 2026-12-14; archiving its code does not resume it.

All repository documentation, comments, and interface copy must be English. External schema identifiers and language-specific matching fixtures use ASCII Unicode escapes where exact runtime values are required. See [contributing](CONTRIBUTING.md).

## Upstream

Based on [CondenseIt](https://github.com/wildlifechorus/condenseit), under its [MIT license](LICENSE). The original documentation is retained in the [upstream README](docs/upstream-readme.md).
