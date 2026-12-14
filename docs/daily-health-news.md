# News Workflow Operations

The default health edition uses the [Windows workbench](../workbench/README.md) for WeChat collection, Feishu readback, and Xiumi layout. See the [desktop workflow](health-desktop-workflow.md).

## Historical review

The Docker administration interface provides historical reviews, source catalogs, and logs. From the repository root:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

Open the local [administration page](http://localhost:8899). The legacy collection entry point and server-side schedule are disabled for this edition. The workbench connects to signed-in local WeChat, browser, and Codex sessions.

## Other topic packs

Use a separate configuration or select a pack with `TOPIC_PACK`. Each pack controls its collectors, models, briefing schedule, and Feishu delivery. See [configuration](configuration.md) and [deployment](deployment.md).

## Migration

Preserve local `.env`, `data/`, `storage/`, `logs/`, and `backups/`. Also preserve `workbench/data/`, local workbench configuration, and actual product assets. Restore them using the [workbench guide](../workbench/README.md).
