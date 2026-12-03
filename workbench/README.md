# 大健康新闻简报工作台

需要 Windows、Node.js 24、PowerShell 7、已登录的 Codex 桌面端和微信客户端。把飞书配置放在仓库根目录的本机 `.env`，然后双击 `open-workbench.cmd`。它在本机启动后台，并打开 [工作台](http://127.0.0.1:8765/)。网页关闭后后台仍可执行任务。执行电脑操作期间请保持桌面解锁。

## 操作顺序

1. 在「新闻摘取」选择发布日期下限和目标条数。按关键词从微信全局搜索框查看公众号文章。列表以飞书逐条回读通过的结果为准。
2. 在「秀米排版」选未排期记录，或用「排版这一批」沿用采集结果。每期五条，保存并核对草稿后回填飞书展示期号。
3. 在「检查核对」核对公众号原文、图片、商品入口和期号。可单独提交支持修正的项目。
4. 在「额度与定时」设定停线、复查间隔、自动续跑、单次或每日启动。定时按北京时间。过期的单次定时在下次启动时清除。已取消任务在启动时移出列表，任务目录中的核对记录可供追溯。

## 本机配置

- 飞书配置使用仓库根目录的 `.env`。字段和表权限见[桌面工作流](../docs/health-desktop-workflow.md)。
- 把[商品素材库模板](xiumi-products/catalog.example.md)复制到 `xiumi-products/catalog.md`，填入本机已确认的商品链接和图片。
- 任务状态、候选、写入回执和日志在 `data/`。已知的旧草稿可通过 `data/known-drafts.json` 记录，格式为 `[{"issue":1,"url":"https://xiumi.us/studio/v5#/paper/for/123/cube/0"}]`。
- 如果工作台放在仓库外，可在工作台目录创建 `workbench.local.json`，将 `newsRepo` 指向新闻仓库。可用 `data` 指定现有本机数据目录，并用 `codexWorkspace` 指定任务工作区。相对路径按工作台目录解析。环境变量 `WORKBENCH_NEWS_REPO` 和 `WORKBENCH_DATA` 可覆盖对应目录。

打不开网页时先双击启动脚本，查看 `data/server-error.log`。微信操作需要桌面权限时，按实际提示处理，再从最近任务续跑。更多说明见[电脑操控说明](https://learn.chatgpt.com/docs/computer-use)。
