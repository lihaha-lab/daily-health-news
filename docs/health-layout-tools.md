# 排版辅助工具与代码归档

2026-12-14 整理。新闻采集和秀米排版任务已按用户要求停止，不再自动续做。当前操作仅为代码归档。

## 代码位置

| 目录 | 内容 |
| --- | --- |
| `workbench/` | 本机网页、后台、额度读取、任务调度、飞书快照和期号回填 |
| `scripts/health/` | 飞书会话、增量写入、快照导出、HTML 排版和本地辅助工具 |
| `src/condenseit/` | 新闻后台、审核规则、采集和简报服务 |
| `frontend/` | 原有后台前端 |
| `tests/`、`workbench/workflow.test.mjs` | 离线验证 |

仓库中的工作台版本比旧的独立 `health-brief-workbench` 目录更新，因此保留仓库版本。旧运行目录中的 `prepare_queue.py`、`fetch_sources.py`、`render_preflight.py` 合并到 `scripts/health/layout_tools.py`。原来写死的期号、记录编号、商品素材和编辑文案由输入文件提供，避免将本机业务数据混进源码。

## 离线准备队列

```sh
python scripts/health/layout_tools.py queue data/review-before.json data/queue-new.json --month 2026-11 --starting-issue 29
```

输入是飞书快照，包含 `daily`、`reference` 两个记录数组。工具只选指定月份、未排期且状态为“自动选入”的记录，按发布日期从早到晚排序，每五条一组。排除已展示、人工淘汰和同原文重复项。可重复传入 `--reserve-record-id`，预留其他任务使用的记录及其同原文。

队列仅为候选，必须另行核对同事件去重、选题适配、实际来源和配图。工具不改飞书状态或展示期号。

## 公开原文读取

```sh
python scripts/health/layout_tools.py fetch data/issue-input.json data/source-readback-new
```

支持文章数组、含 `articles` 的单期对象或含 `groups` 的队列。每条包含 `recordId` 和公众号长期 `url`。只进行普通公开 HTTP 读取，最多三个并发；新建目录保存 HTML 和 `source-readback.json`，不登录或绕过验证。

`body_available_needs_editor_review` 只表示取得了疑似正文，仍需编辑核读。`blocked_or_no_article_body` 不能证明链接失效，也不能被记作原文已核读。输出包含真实业务记录，应留在本地 `data/`。

## 本地预检与排版

```sh
python scripts/health/layout_tools.py preflight data/issue-input.json data/preflight-new.json --readbacks data/source-readback-new/source-readback.json
node scripts/health/render-issue.mjs data/issue-input.json data/issue-new.html
```

预检检查五条新闻、五个稳定且不同的公众号链接及文本字段，并单独记录原文 HTTP 可用性、图片核验标记。保存回读、小屏复核和飞书同步始终为未完成，不能用本地结果代替平台验收。预检回执、HTML 输出都拒绝覆盖已有文件。

HTML 渲染器需要完整的五条新闻及可加载的 HTTPS 图片；字段见[桌面工作流](health-desktop-workflow.md)。本地 HTML 是备稿，实际秀米草稿仍需在编辑器中核验。

## 固定格式

- 速览使用独立编号栏和可伸缩标题栏；换行与标题首字对齐。
- 新闻标题 15px 加粗，红底白字标签 11px；摘要、启示标签 12px 暗红加粗，正文 14px、行距 1.8。
- 新闻卡片边框 1px `#e8e4db`，圆角 12px；来源 12px 灰色，保留原文发布日期和独立原文入口。
- 每条有配图；资料图、示意图、AI 图明确标注，不能称作本案现场图。封面从当期正文图选择。
- 默认商品为十二导联心电记录仪、养心能量包。血压相关话题可加预适应训练；商品相关性不构成疗效依据。
- 商品统一为全宽原生卡片：18px 标题、等宽图片、说明、独立左对齐的暗红加粗下划线入口、居中 128px 二维码。保留完整链接参数，不删除 `butler_id` 或 `referrer`。
- 检查刊头和页尾期号、全部占位、标题孤行、图注、卡片间距及小屏效果。保存后刷新回读，通过后才回填展示期号。没有发布指令时仅保存草稿。

## 停止时的稿件状态

| 期号 | 已记录状态 | 尚未完成 |
| --- | --- | --- |
| 24 | 版式已保存并回读 | 飞书 22/24 映射待单独核对 |
| 25 | 文字与商品入口已保存 | 现有图片及整期小屏待完整复核 |
| 26 | 文字和商品区已保存 | 五张图片、封面、整期复核 |
| 27 | 排版复核、保存回读、飞书期号回填已完成 | 两张既有 AI 图已明确标注，不能称作五张原文照片 |
| 28 | 全文、三商品卡、四张既有图和封面已保存 | 第五张配图、补图后复核及飞书回填 |
| 29 | 五条正文、速览、五个原文链接、小行动、话题、文末期号已保存；两商品链接参数已核对 | 五张配图、封面、部分边框、换行和最终小屏复核；未回填飞书 |

详细业务快照、候选、实际链接、图片、工具结果和回执保留在本机，未纳入公开仓库。停止状态不表示这些草稿已全部验收；恢复任何排版或采集均需新的用户指令。

## 验证

```sh
node --test workbench/workflow.test.mjs
python -m unittest discover -s tests -p test_layout_tools.py
```

以上验证无需飞书凭证，不访问微信或秀米，不发布内容。
