# Health News Workbench

Requires Windows, Node.js 24, PowerShell 7, a signed-in Codex desktop app, and WeChat. Place Feishu configuration in the repository root's local `.env`, then double-click `open-workbench.cmd`. It starts the local backend and opens the [workbench](http://127.0.0.1:8765/). Closing the webpage does not stop backend tasks. Keep the desktop unlocked during computer operations.

## Workflow

1. **Collect news:** set the earliest publication date and target count, then use global WeChat article search. Results count only after a Feishu readback confirms them.
2. **Lay out drafts:** choose unassigned articles or reuse a collected batch. Each issue contains five articles. Save and verify the draft before assigning its issue in Feishu.
3. **Review results:** verify originals, images, product links, and issue numbers. Individual supported findings can be submitted for repair.
4. **Quota and schedule:** configure quota floors, recheck intervals, automatic resume, and one-time or daily startup. Time is interpreted in `Asia/Shanghai`. Expired one-time schedules are cleared on startup. Canceled jobs leave the visible list on startup; their task-directory receipts remain available for audit.

## Local configuration

- Feishu credentials come from the repository root's `.env`. See [desktop workflow](../docs/health-desktop-workflow.md) for required fields and permissions.
- Copy the [product-catalog template](xiumi-products/catalog.example.md) to `xiumi-products/catalog.md`, then provide locally verified product URLs and images.
- Task state, candidates, write receipts, and logs live in `data/`. Existing drafts can be indexed in `data/known-drafts.json`, using `[{"issue":1,"url":"https://xiumi.us/studio/v5#/paper/for/123/cube/0"}]`.
- For a workbench outside the repository, create `workbench.local.json` and set `newsRepo` to the news repository. Optional `data` and `codexWorkspace` fields select an existing local data directory and task workspace. Relative paths resolve from the workbench directory. `WORKBENCH_NEWS_REPO` and `WORKBENCH_DATA` override their respective paths.

If the page does not open, run the launcher and inspect `data/server-error.log`. Handle actual desktop permission prompts, then resume the existing task instead of creating a duplicate. See the [computer-use guide](https://learn.chatgpt.com/docs/computer-use).
