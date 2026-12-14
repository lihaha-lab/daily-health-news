# Layout Tools and Code Archive

Archived on 2026-12-14. The user stopped the continuous news-collection and Xiumi-layout task. Code archiving does not resume it.

## Source map

| Directory | Contents |
| --- | --- |
| `workbench/` | Local interface, backend, quota reading, scheduling, Feishu snapshots, and issue assignment |
| `scripts/health/` | Feishu sessions, incremental appends, snapshot export, HTML rendering, and local helpers |
| `src/condenseit/` | News backend, review policy, collectors, and briefing services |
| `frontend/` | Original administration frontend |
| `tests/` and `workbench/workflow.test.mjs` | Offline verification |

The repository workbench is newer than the old standalone `health-brief-workbench` copy and remains authoritative. The run-directory scripts `prepare_queue.py`, `fetch_sources.py`, and `render_preflight.py` were consolidated into `scripts/health/layout_tools.py`. Previously hardcoded issue numbers, record IDs, product assets, and editorial copy now come from local inputs.

## Prepare a local queue

```sh
python scripts/health/layout_tools.py queue data/review-before.json data/queue-new.json --month 2026-11 --starting-issue 29
```

The input snapshot contains `daily` and `reference` record arrays. Select automatically chosen, unassigned articles in the requested month, oldest first, in groups of five. Exclude previously assigned originals, human rejections, and duplicate originals. Repeat `--reserve-record-id` to reserve articles and their duplicate originals for another task.

A queue remains a candidate list. Separately verify event deduplication, topic suitability, actual sources, and images. This tool does not change Feishu review states or issue assignments.

## Read public originals

```sh
python scripts/health/layout_tools.py fetch data/issue-input.json data/source-readback-new
```

Input can be an article array, an issue with `articles`, or a queue with `groups`. Each article supplies `recordId` and a stable WeChat `url`. Ordinary public HTTP requests use at most three concurrent workers. A new output directory stores HTML and `source-readback.json`. The tool does not log in or bypass verification.

`body_available_needs_editor_review` means that a probable article body was retrieved; editorial review is still required. `blocked_or_no_article_body` does not prove that a link is dead and must not be recorded as successful original review. Outputs contain real business records and belong in local `data/`.

## Local preflight and rendering

```sh
python scripts/health/layout_tools.py preflight data/issue-input.json data/preflight-new.json --readbacks data/source-readback-new/source-readback.json
node scripts/health/render-issue.mjs data/issue-input.json data/issue-new.html
```

Preflight checks five articles, five distinct stable originals, and required text fields. It separately records HTTP body availability and image-verification flags. Cloud save/readback, mobile acceptance, and Feishu synchronization remain false. Preflight receipts and HTML output refuse to overwrite existing files.

The HTML renderer requires five complete articles and loadable HTTPS images. See the [desktop workflow](health-desktop-workflow.md). Local HTML remains a draft until reviewed in the actual editor.

## Formatting contract

- Use independent overview number and headline columns, with wrapped headlines aligned to their first character.
- News headlines are 15px bold; topic labels are 11px white on dark red. Summary and takeaway labels are 12px dark-red bold, with 14px body text and 1.8 line height.
- News cards have a 1px `#e8e4db` border and 12px radius. Sources are 12px gray and retain each original date and independent original link.
- Every article needs an image. Label file photos, illustrations, and AI images accurately; do not present them as case-scene photographs. Choose the cover from the current issue's body images.
- Default products are the 12-lead ECG recorder and Heart Care Energy Pack. Blood-pressure topics may include Preconditioning Training. Product relevance is not evidence of medical efficacy.
- Use one full-width native product-card design: 18px title, equal-width image, description, separate left-aligned dark-red bold underlined details link, and centered 128px QR code. Preserve complete `butler_id` and `referrer` parameters.
- Check masthead and footer issue numbers, placeholders, short final lines, captions, spacing, and mobile appearance. Save, refresh, and read back before assigning the issue in Feishu. Publish only with an explicit publishing instruction.

## State when stopped

| Issue | Recorded result | Remaining work |
| --- | --- | --- |
| 24 | Formatting saved and read back | Separately verify the Feishu issue 22/24 mapping |
| 25 | Text and product entries saved | Recheck existing images and the whole mobile layout |
| 26 | Text and product section saved | Five images, cover, and final review |
| 27 | Layout review, save/readback, and Feishu issue assignment complete | Two existing AI images are explicitly labeled; do not describe all five images as original photographs |
| 28 | Text, three product cards, four existing images, and cover saved | Fifth image, post-image review, and Feishu assignment |
| 29 | Five bodies, overview, five original links, action, discussion, and footer saved; two complete product links checked | Five images, cover, some borders and line wrapping, final mobile review; no Feishu assignment |

Detailed business snapshots, candidates, actual links, images, tool results, and receipts remain local and were excluded from the public repository. A stopped task does not mean every draft passed acceptance. Resume collection or layout only after a new user instruction.

## Verification

```sh
node --test workbench/workflow.test.mjs
python -m unittest discover -s tests -p test_layout_tools.py
```

These checks need no Feishu credentials, do not access WeChat or Xiumi, and do not publish content.
