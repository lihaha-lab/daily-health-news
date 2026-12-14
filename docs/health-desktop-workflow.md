# Desktop Health News Workflow

## Collect and review WeChat articles

1. Use `scripts/health/export-review-state.ps1` to read both Feishu tables. Review current human decisions, rejection reasons, and previous records. Apply the [screening rules](../config/topic-packs/health/SCREENING_RULES.md); human decisions take priority.
2. Start from the global search box above the WeChat desktop chat list. Enter a topic keyword and open article search results. Prefer newest-first sorting when available. Search across publishers and assess the actual publisher and original content. Open only preliminary matches; do not browse each account's historical-message page. Record the keyword and last reviewed result or date. Convert old account-based checkpoints to global-keyword checkpoints and deduplicate against Feishu.
3. Collect originals published on or after 2026-11-01. Verify the publisher, title, date, brief excerpt, and stable original URL. Deduplicate both identical articles and the same event across publishers. Preserve uncertainty when a diagnosis or cause of death is unconfirmed.
4. Append eligible candidates to the daily-news table with automatic-selection status. Pending, automatically selected, accepted, and rejected are distinct external states. Preserve human decisions and reasons.

Start collection, layout, and review from the [Windows workbench](../workbench/README.md). The default health edition uses `desktop_only` to delegate new tasks to that workbench. Historical account records and review decisions remain available.

## Feishu scripts

Run PowerShell 7. Configure `FEISHU_APP_ID`, `FEISHU_APP_SECRET`, `FEISHU_BITABLE_APP_TOKEN`, and `FEISHU_REVIEW_TABLE_ID` in the repository root's local `.env` or process environment. The app needs read access to both tables and permission to append daily-news records. Before writing, the scripts validate the destination table against its name and configuration. Exact external names are kept as ASCII Unicode escapes in source code.

```powershell
pwsh -File scripts/health/export-review-state.ps1 -OutputPath ./data/review-before.json
pwsh -File scripts/health/append-daily-news.ps1 -CandidatePath ./data/candidates.json -ReceiptPath ./data/append-receipt.json -CollectedOn 2026-11-27
```

Create `data/` first and use new snapshot and receipt paths for every batch. Candidate input is a JSON array with `title`, `source`, `date` (`YYYY-MM-DD`), `url`, and `excerpt`, plus optional `topic`. Use `-FromDate` to set the publication cutoff. Scripts compare normalized titles and stable original identities across both tables, append only automatic selections, and read each record back. Review same-event duplicates before preparing candidates. `-CopyFromReview` is reserved for an editor-authorized transfer of an existing pending review article. Process write batches sequentially. After interruption, use a new receipt and rely on existing-record deduplication.

## Issues and layout drafts

Select five eligible articles for an issue. Check duplicate events, original links, and image-to-story correspondence. Use about two sentences for the summary and one concrete takeaway. Each story needs an original image, or a clearly labeled illustration when no suitable original image exists. Choose the cover from that issue's body images. Write the action and discussion prompt for the current stories.

```sh
node scripts/health/render-issue.mjs data/issue.json data/issue.html
```

Input fields are `number`, `title`, `intro`, `action`, `discussion`, `footer`, `articles`, and optional `products`. Each of five articles supplies `topic`, `title`, `imageUrl`, `summary`, `takeaway`, `source`, `date`, and `url`. Each of up to four products supplies `title`, `imageUrl`, `description`, `url`, and optional `qrUrl`. Images must use editor-loadable HTTPS URLs. Starting with issue 2, omit the date from the masthead while retaining each original publication date in its source section.

The default products are the 12-lead ECG recorder and Heart Care Energy Pack. Relevant blood-pressure topics may include Preconditioning Training. Use identical full-width native cards: title, equal-width product image, description, a separate left-aligned details link, and centered 128px QR code. Preserve complete `butler_id`, `referrer`, and other URL parameters. Product relevance does not establish medical efficacy.

Generated HTML is a local layout draft. Check mobile title indentation, all five images, all five original links, and every product entry in Xiumi. Save, refresh, and read back the draft before assigning the issue in Feishu. Publishing requires a separate explicit instruction. Keep credentials, real snapshots, candidates, and receipts local.

See the [layout-tools archive](health-layout-tools.md) for queue preparation, public-source readback, local preflight, and the stopped task's state. Passing local preflight does not prove Xiumi save/readback or mobile acceptance.
