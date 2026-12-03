# 新闻工作流运行说明

默认健康主题用[Windows 工作台](../workbench/README.md)完成微信采集、飞书回读和秀米排版。详见[桌面流程](health-desktop-workflow.md)。

## 查看历史审核

Docker 管理页可查阅历史审核、来源目录和日志。需要时在仓库根目录运行：

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

在本机打开 [管理页](http://localhost:8899)。该主题的旧采集入口和服务器端定时已停用。工作台在本机连到登录后的微信、浏览器和 Codex。

## 其他主题

其他主题可使用独立配置或通过 `TOPIC_PACK` 选择相应主题包。通用抓取器、模型、简报定时与飞书投递由各主题的配置决定。见[配置说明](configuration.md)和[部署说明](deployment.md)。

## 数据迁移

保存 `.env`、`data/`、`storage/`、`logs/` 和 `backups/`。Windows 工作台另外保存 `workbench/data/`、本机配置和实际商品素材。按[工作台配置](../workbench/README.md)恢复。
