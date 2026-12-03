"""CondenseIt command-line interface."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import click
from rich.console import Console
from rich.panel import Panel

from condenseit.config import DesktopWorkflowOnlyError, get_config_path, load_config
from condenseit.services.digest_runner import execute_digest
from condenseit.services.health_review_queue import run_review_queue
from condenseit.services.post_run_format import format_post_run_lines
from condenseit.store.database import ContentStore
from condenseit.store.wechat_catalog import load_wechat_catalog, select_accounts

console = Console()


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@click.group()
@click.version_option()
def cli() -> None:
    """CondenseIt: AI-powered personal news digest."""


@cli.command()
@click.option("--dry-run", is_flag=True, help="Collect without LLM.")
@click.option("--no-deploy", is_flag=True, help="Skip VPS rsync.")
@click.option("--config", "-c", default=None, help="Path to config.yaml.")
@click.option("-v", "--verbose", is_flag=True)
def run(
    dry_run: bool,
    no_deploy: bool,
    config: str | None,
    verbose: bool,
) -> None:
    """Run the digest pipeline once."""
    _setup_logging(verbose)

    with console.status("[bold green]Running..."):
        try:
            result = execute_digest(
                config,
                dry_run=dry_run,
                skip_deploy=no_deploy,
            )
        except DesktopWorkflowOnlyError as error:
            raise click.ClickException(str(error)) from error
        stats = result["stats"]
        post = result.get("post")
        post_lines = format_post_run_lines(post if isinstance(post, dict) else None)
        console.print(
            Panel(
                "\n".join(post_lines),
                title="Post-run",
                style="cyan",
            ),
        )

    console.print(
        Panel(
            f"Digest complete.\n"
            f"Articles: {stats['articles_count']}\n"
            f"Videos: {stats.get('videos_count', 0)}\n"
            f"Time: {stats['processing_time']}\n"
            f"Model: {stats['model']}",
            title="CondenseIt",
            style="green",
        ),
    )


@cli.command()
@click.option("--config", "-c", default=None, help="Path to config.yaml.")
@click.option("--target", default=100, type=click.IntRange(1, 100))
@click.option(
    "--lookback-days",
    default=None,
    type=click.IntRange(1, 90),
    help="Publication window; defaults to the account catalog settings.",
)
@click.option(
    "--start-account",
    default=None,
    type=click.IntRange(1, 1000),
    help="Start at this 1-based account position; otherwise resume the saved scan.",
)
def review_run(
    config: str | None,
    target: int,
    lookback_days: int | None,
    start_account: int | None,
) -> None:
    """Collect news leads for human screening without publishing a digest."""
    _setup_logging(False)
    try:
        result = run_review_queue(
            config,
            target=target,
            lookback_days=lookback_days,
            start_account=start_account,
        )
    except DesktopWorkflowOnlyError as error:
        raise click.ClickException(str(error)) from error
    console.print(result)


@cli.command()
@click.option("--config", "-c", default=None, help="Path to config.yaml.")
def sources_check(config: str | None) -> None:
    """Validate the editable WeChat catalog without collecting or publishing."""
    settings = load_config(config)
    if not settings.wechat_sources.enabled:
        raise click.ClickException("This topic pack does not use a WeChat catalog")
    catalog = load_wechat_catalog(settings.wechat_sources.catalog_path)
    day = datetime.now(
        ZoneInfo(str(settings.schedule.get("timezone") or "Pacific/Auckland"))
    ).date()
    selected = select_accounts(
        catalog, settings.wechat_sources.max_accounts_per_run, day
    )
    console.print(
        {
            "file": settings.wechat_sources.catalog_path,
            "records": len(catalog.accounts),
            "active_accounts": len(catalog.active_accounts()),
            "accounts_this_run": len(selected),
            "lookback_days": settings.wechat_sources.lookback_days,
        }
    )


@cli.command()
@click.option("--port", default=8899, help="HTTP port.")
@click.option("--host", default="127.0.0.1", help="Bind host.")
@click.option("--config", "-c", default=None, help="Path to config.yaml.")
def serve(port: int, host: str, config: str | None) -> None:
    """Start web UI and admin panel."""
    import uvicorn

    from condenseit.web.app import create_app

    app = create_app(config)
    console.print(f"[bold]CondenseIt[/] http://{host}:{port}/")
    console.print(f"  Admin: http://{host}:{port}/admin/")
    uvicorn.run(app, host=host, port=port, log_level="info")


@cli.command()
@click.option("--config", "-c", default=None, help="Path to config.yaml.")
def migrate(config: str | None) -> None:
    """Apply SQLite schema migrations (safe to run while the web service is stopped)."""
    load_config(config)
    db_path = ContentStore.migrate()
    console.print(f"[green]Migrations applied.[/] Database: {db_path}")


@cli.command()
@click.option("--config", "-c", default=None)
def status(config: str | None) -> None:
    """Show config path and latest digest info."""
    cfg = load_config(config)
    store = ContentStore()
    latest = store.latest_digest()
    console.print(f"Config: {get_config_path(config)}")
    console.print(f"Model:  {store.get_setting('model', cfg.model)}")
    console.print(f"Provider: {store.get_setting('llm_provider', cfg.llm.provider)}")
    console.print(f"Ollama: {cfg.llm.ollama_host}")
    if latest:
        console.print(f"Latest digest id: {latest['id']} at {latest['created_at']}")
    else:
        console.print("No digests yet.")
