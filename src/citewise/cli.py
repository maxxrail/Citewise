"""`citewise` command-line entry point."""

from __future__ import annotations

import sys
from pathlib import Path

import typer

from citewise.content_cli import content_app
from citewise.core.config import get_settings
from citewise.core.logging import configure_logging
from citewise.crawl_cli import crawl_app
from citewise.eval_cli import exp_app
from citewise.extract_cli import eval_app, extract_app, metrics_app
from citewise.factcheck_cli import factcheck_app, kb_app
from citewise.panel_cli import panel_app
from citewise.scan_cli import scan_app, schedule_app, worker

app = typer.Typer(help="Citewise: AI-search visibility platform.", no_args_is_help=True)
app.add_typer(panel_app, name="panel")
app.add_typer(scan_app, name="scan")
app.add_typer(schedule_app, name="schedule")
app.add_typer(extract_app, name="extract")
app.add_typer(metrics_app, name="metrics")
app.add_typer(eval_app, name="eval")
app.add_typer(kb_app, name="kb")
app.add_typer(factcheck_app, name="factcheck")
app.add_typer(content_app, name="content")
app.add_typer(exp_app, name="exp")
app.add_typer(crawl_app, name="crawl")
app.command()(worker)

demo_app = typer.Typer(help="Demo workspace for the dashboard (mock mode).", no_args_is_help=True)
app.add_typer(demo_app, name="demo")


@demo_app.command("seed")
def demo_seed(
    if_empty: bool = typer.Option(
        False, help="Container start: seed only if needed (a partial seed is rebuilt)."
    ),
    reset: bool = typer.Option(False, help="Delete the demo brands' data and seed again."),
    weeks: int = typer.Option(4, min=1, max=12, help="Weekly scans per brand."),
    size: int = typer.Option(40, min=5, max=50, help="Prompts per scan."),
    log_lines: int = typer.Option(60_000, min=1_000, help="Synthetic access-log lines per brand."),
    evals: bool = typer.Option(True, help="Also run and store the eval suites."),
) -> None:
    """Two brands x N weekly scans, KB + FactCheck, content drafts, crawler logs, evals:
    every number produced by the real pipeline in mock mode (no keys, no cost)."""
    from citewise.core.db import get_sessionmaker
    from citewise.services.demo import demo_state, ensure_demo

    factory = get_sessionmaker()
    state = demo_state(factory)
    if not if_empty and not reset and state in ("seeded", "partial", "user_data"):
        typer.echo(
            f"demo seed: the database is not empty ({state}). Use --reset to rebuild the demo "
            "brands, or --if-empty to seed only when needed.",
            err=True,
        )
        raise typer.Exit(1)
    outcome, summary = ensure_demo(
        factory, get_settings(), reset=reset, weeks=weeks, size=size, log_lines=log_lines,
        with_evals=evals, say=typer.echo,
    )  # fmt: skip
    typer.echo(f"demo seed: {outcome}" + (f" {summary}" if summary else ""))


def _utf8_console() -> None:
    """Make stdout/stderr UTF-8 (unencodable chars replaced, never raised).

    On Windows, piped or redirected output defaults to cp1252, so printing a prompt or topic
    label in Japanese or with an emoji raised UnicodeEncodeError after the work was committed.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


@app.callback()
def main() -> None:
    _utf8_console()
    configure_logging()


@app.command()
def seed(
    directory: Path | None = typer.Option(
        None, help="Folder of brand YAMLs (default data/brands)."
    ),
) -> None:
    """Load example brands from YAML into the database (safe to re-run)."""
    from citewise.core.db import session_scope
    from citewise.services.brands import seed_brands

    directory = directory or get_settings().brands_dir
    with session_scope() as session:
        created, updated = seed_brands(session, directory)
    typer.echo(f"Seeded brands from {directory}: {created} created, {updated} updated.")


@app.command()
def config() -> None:
    """Show non-secret configuration (mode, DB host, model IDs, which keys are set)."""
    s = get_settings()
    typer.echo(f"mode: {s.citewise_mode}")
    typer.echo(f"database: {s.database_url.split('@')[-1]}")
    for field in ("model_extract", "model_judge", "model_generate", "model_embed"):
        typer.echo(f"{field}: {getattr(s, field)}")
    for key in ("openai", "anthropic", "gemini", "perplexity"):
        present = getattr(s, f"{key}_api_key") is not None
        typer.echo(f"{key.upper()}_API_KEY: {'set' if present else 'missing'}")


if __name__ == "__main__":
    app()
