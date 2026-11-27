# 每日健康新闻桌面工作流

## 公众号采集与审核

1. 用 `scripts/health/export-review-state.ps1` 回读飞书「每日新闻」和「新闻调试表格」，查看最新人工入选、淘汰理由和旧条目。按 [筛选规则](../config/topic-packs/health/SCREENING_RULES.md) 判定内容，人工状态优先。
2. 在微信客户端按 [公众号清单](../config/topic-packs/health/wechat_news_sources_cn.yaml) 和最近记录的账号、关键词、日期位置接续，优先查看权威公众号和最新发布。仅把核读过的原文计入候选。记下本次最后处理的账号、关键词及所到日期，便于下次接续。
3. 从 2026-11-01 起筛选。以原文发布日期为准，核对公众号名、标题、短摘录和长期原文链接；跨账号按同事件及同科普内容去重。核实不了的死因和诊断保持原报道的不确定性。
4. 把符合标准的候选写进「每日新闻」，状态设为「自动选入」。四种状态是「待审」「自动选入」「入选」「淘汰」。编辑确认后可分配展示期号。

`condenseit review-run` 是项目自带的公开索引采集入口，按健康配置运行并写入「新闻调试表格」。桌面微信检索和原文核读由已登录的客户端完成。

## 飞书脚本

用 PowerShell 7 运行。在项目根目录的 `.env` 或进程环境配置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_BITABLE_APP_TOKEN`、`FEISHU_REVIEW_TABLE_ID`。应用需要两表的读取权限，以及「每日新闻」的添加记录权限。写入前脚本按表名和配置核对目的表。

```powershell
pwsh -File scripts/health/export-review-state.ps1 -OutputPath ./data/review-before.json
pwsh -File scripts/health/append-daily-news.ps1 -CandidatePath ./data/candidates.json -ReceiptPath ./data/append-receipt.json -CollectedOn 2026-11-27
```

先建立 `data/`，每批使用新的快照和回执路径。候选文件是 JSON 数组，每条包含 `title`、`source`、`date`（YYYY-MM-DD）、`url`、`excerpt`，可带 `topic`。日期下限可用 `-FromDate` 设置。脚本比较两个表的规范化标题和原文链接，只追加「自动选入」，逐条读回确认。相同事件的不同标题应在生成候选前核对。若经编辑明确授权把调试表的已有待审稿转入每日新闻，可用 `-CopyFromReview`。每批串行执行。中断后使用新回执重跑，由现有记录去重。

## 期号和秀米底稿

按展示期号取五条编辑已入选的新闻，核对同篇重复、原文链接和图文对应。摘要两句话交代关键信息，启示一句给出具体风险管理提示。每条配一张对应原文图；原文没有可用图时可制作并标注示意图。封面从当期正文选一张。每一期的小行动和话题按选题编写。

```sh
node scripts/health/render-issue.mjs data/issue.json data/issue.html
```

输入 JSON 字段为 `number`、`title`、`intro`、`action`、`discussion`、`footer`、`articles` 和可选的 `products`。五条新闻各提供 `topic`、`title`、`imageUrl`、`summary`、`takeaway`、`source`、`date`、`url`。商品项包含 `title`、`imageUrl`、`description`、`url`，最多两项，按新闻主题选择并核对入口。图片使用编辑器可加载的 HTTPS 地址。第二期起刊头不显示日期，来源行保留原文发布日期。

生成的 HTML 是可预览的排版底稿。将内容复制到秀米后检查手机端标题缩进、五张图、五篇原文链接及商品入口，再保存草稿。秀米复制、公众号草稿保存、平台支持的商品入口和发布都在对应编辑器内进行。将凭证、真实快照、候选和回执留在本地。
