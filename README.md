# 每日健康新闻

在 Windows 桌面将微信公众号原文核读、飞书筛选和秀米草稿串成一条工作流。选题以心脑血管健康为主。

## 启动

安装 Node.js 24、PowerShell 7 和已登录的 Codex 桌面端。保持微信和浏览器可用。在仓库根目录创建本机 `.env` 并填写飞书配置，然后双击 `workbench/open-workbench.cmd`。默认打开 [工作台](http://127.0.0.1:8765/)。

1. **新闻摘取** 在微信全局搜索框按关键词搜公众号文章。按照飞书最新审核反馈去重并筛选，将合格项写入「每日新闻」，状态为「自动选入」。
2. **秀米排版** 从飞书取五条未排期新闻，核对原文、图片和商品入口。保存草稿后回填展示期号。
3. **检查核对** 对照秀米草稿和飞书检查期号、链接、配图及商品卡。可从工作台提交指定项目修正。

工作台以北京时间执行定时，按五小时和每周额度停线控制续跑。详见[工作台配置](workbench/README.md)、[桌面工作流](docs/health-desktop-workflow.md)和[选题规则](config/topic-packs/health/SCREENING_RULES.md)。

## 历史审核与通用简报

默认健康主题只从 Windows 工作台发起新采集和排版。Docker 页面仍可查阅历史审核、账号资料和日志。其他明确配置的主题可使用原有 CondenseIt 简报功能。见[后台使用说明](docs/daily-health-news.md)。

## 本机数据

飞书凭证、任务状态、回执和实际商品素材保存在本机。仓库提供工作台源码和配置模板。迁移时按[工作台配置](workbench/README.md)带上所需的本机资料。

排版辅助脚本、固定格式、离线验证和停止时的稿件状态见[排版工具归档](docs/health-layout-tools.md)。2026-12-14 的连续采集与排版任务已停止，代码归档不触发续跑。

## 开源来源

本项目基于 [CondenseIt](https://github.com/wildlifechorus/condenseit)，遵循原项目的 [MIT 许可证](LICENSE)。原项目说明见 [上游 README](docs/upstream-readme.md)。
