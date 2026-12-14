# English-only repository plan

## Goal
Use English for all repository documentation, comments, interface copy, and GitHub metadata. No literal Han characters may remain in tracked files.

## Steps
1. Inventory tracked content and public repository metadata.
2. Translate documentation and visible interface copy.
3. Preserve external schema names and language-specific matching data with ASCII Unicode escapes.
4. Add a language-policy check and run affected tests, lint, and builds.
5. Commit, upload, and verify the remote revision and CI.

## Constraints
The news-layout task remains stopped. Do not modify production Feishu data, resume desktop tasks, rewrite shared Git history, or upload local runtime data.

## Validation result
The local acceptance criteria passed: zero literal Han/CJK characters, 275 backend tests, nine workbench tests, frontend build, lint, and PowerShell parsing. Delivery is recorded by the GitHub revision and its Actions run.
