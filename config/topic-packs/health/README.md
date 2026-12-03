# 健康主题

本主题从 Windows 工作台运行。默认配置中的 `health_review.desktop_only` 禁用 Docker 管理页及 CLI 的采集和简报执行入口。工作台直接在微信全局搜索框按关键词找公众号文章，根据[筛选规则](SCREENING_RULES.md)和飞书最新人工标签筛选。

`wechat_news_sources_cn.yaml` 保留公众号身份和历史核对资料。管理员仍可查看来源库，也可用 `condenseit sources-check` 验证名单。新增选题按微信原文、实际发布者和发布日期核实。

- 新稿写入飞书「每日新闻」，标为「自动选入」。
- 「新闻调试表格」供回读历史审核和去重。
- 秀米稿件每期五条，保存后核对并回填期号。

使用方法见[桌面工作流](../../../docs/health-desktop-workflow.md)。
