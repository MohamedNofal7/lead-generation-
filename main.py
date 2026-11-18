"""
Pioneers IT Lead Generation Pipeline
Entry point for all modes: pipeline, dashboard, scheduler, report.
"""
import os
import sys
from pathlib import Path

import click
from loguru import logger
from rich.console import Console
from rich.table import Table

console = Console()


def _setup_logging():
    logger.remove()
    log_level = os.getenv("LOG_LEVEL", "INFO")
    logger.add(sys.stderr, level=log_level, format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
    logger.add("logs/pipeline.log", rotation="10 MB", retention="30 days", level="DEBUG")
    Path("logs").mkdir(exist_ok=True)
    Path("data").mkdir(exist_ok=True)


@click.group()
def cli():
    """Pioneers IT Lead Generation Pipeline"""
    _setup_logging()


@cli.command()
def init():
    """Initialize the database."""
    from database.db import init_db
    init_db()
    console.print("[green]OK Database initialized[/green]")


@cli.command()
@click.option("--max-leads", default=None, type=int, help="Max leads to scrape")
def scrape(max_leads):
    """Run the scraping phase only."""
    from database.db import init_db
    from agents.scraper_agent import ScraperAgent
    init_db()
    console.print("[blue]Starting scrape...[/blue]")
    agent = ScraperAgent()
    result = agent.run(max_leads=max_leads)
    console.print(f"[green]Scrape complete: {result}[/green]")


@cli.command()
@click.option("--batch-size", default=None, type=int, help="Enrichment batch size")
@click.option("--test", "test_mode", is_flag=True, default=False, help="Test mode: enrich 1 company only, skip prompts")
@click.option("--sector", default=None, type=str, help="Filter by sector (e.g. agri_aqua)")
def enrich(batch_size, test_mode, sector):
    """Run the enrichment phase only."""
    from database.db import init_db
    from agents.enrichment_agent import EnrichmentAgent
    init_db()
    if test_mode:
        console.print("[yellow]Test mode: enriching 1 company only, prompts skipped[/yellow]")
    else:
        console.print("[blue]Starting enrichment...[/blue]")
    agent = EnrichmentAgent()
    result = agent.run(batch_size=batch_size, test=test_mode, sector=sector)
    agent.close()
    console.print(f"[green]Enrichment complete: {result}[/green]")


@cli.command()
@click.option("--limit", default=20, type=int, help="Leads to research")
def research(limit):
    """Run the research/brief generation phase."""
    from database.db import init_db
    from agents.research_agent import ResearchAgent
    init_db()
    console.print("[blue]Starting research...[/blue]")
    agent = ResearchAgent()
    result = agent.run(limit=limit)
    console.print(f"[green]Research complete: {result}[/green]")


@cli.command("run")
@click.option("--max-leads", default=None, type=int)
def run_pipeline(max_leads):
    """Run the full pipeline: scrape → enrich → research."""
    from database.db import init_db
    from agents.scraper_agent import ScraperAgent
    from agents.enrichment_agent import EnrichmentAgent
    from agents.research_agent import ResearchAgent
    init_db()

    console.rule("[bold blue]Pioneers IT Lead Gen Pipeline[/bold blue]")

    console.print("\n[bold]Phase 1: Scraping[/bold]")
    scrape_result = ScraperAgent().run(max_leads=max_leads)
    console.print(f"  Saved: {scrape_result['saved']} new leads")

    console.print("\n[bold]Phase 2: Enrichment[/bold]")
    enrich_agent = EnrichmentAgent()
    enrich_result = enrich_agent.run()
    enrich_agent.close()
    console.print(f"  Enriched: {enrich_result['enriched']}, Qualified: {enrich_result['qualified']}")

    console.print("\n[bold]Phase 3: Research[/bold]")
    research_result = ResearchAgent().run(limit=20)
    console.print(f"  Researched: {research_result['researched']} leads")

    console.rule("[bold green]Pipeline Complete[/bold green]")


@cli.command()
def dashboard():
    """Start the web dashboard."""
    from database.db import init_db
    from dashboard.app import create_app
    from config.settings import settings
    init_db()
    console.print(f"[blue]Dashboard starting on http://{settings.dashboard_host}:{settings.dashboard_port}[/blue]")
    create_app().run(
        host=settings.dashboard_host,
        port=settings.dashboard_port,
        debug=settings.dashboard_debug,
    )


@cli.command()
def schedule():
    """Start the background scheduler (blocking)."""
    from database.db import init_db
    from scheduler.pipeline_scheduler import PipelineScheduler
    init_db()
    console.print("[blue]Starting scheduler...[/blue]")
    PipelineScheduler(blocking=True).start()


@cli.command()
def report():
    """Generate and optionally email the weekly report."""
    from database.db import init_db
    from reports.weekly_report import WeeklyReportGenerator
    init_db()
    gen = WeeklyReportGenerator()
    path = gen.generate()
    console.print(f"[green]Report saved: {path}[/green]")
    gen.send_by_email(path)


@cli.command()
@click.option("--sector", required=True, type=str, help="Sector to scan (e.g. agri_aqua, fintech)")
@click.option("--days",   default=30,   type=int,  help="Look-back window in days (default: 30)")
def signals(sector, days):
    """Search Google News for buying signals and save to prospect_signals table."""
    from database.db import init_db
    from agents.signal_agent import SignalAgent, print_summary, show_recent_signals
    init_db()
    agent = SignalAgent(days=days)
    try:
        result = agent.run(sector=sector)
    finally:
        agent.close()
    print_summary(sector, days, result)
    if result["signals_saved"]:
        show_recent_signals(sector)


@cli.command()
def status():
    """Show pipeline status and lead counts."""
    from database.db import init_db, get_db
    from database.models import Lead, Company, LeadStatus
    from sqlalchemy import func
    init_db()

    with get_db() as db:
        by_status = db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()
        total_companies = db.query(func.count(Company.id)).scalar()
        avg_score = db.query(func.avg(Lead.score)).scalar()

    table = Table(title="Lead Pipeline Status")
    table.add_column("Status", style="cyan")
    table.add_column("Count", style="magenta", justify="right")
    for status_val, count in by_status:
        table.add_row(str(status_val.value), str(count))

    console.print(table)
    console.print(f"\nTotal companies: [bold]{total_companies}[/bold]")
    console.print(f"Average lead score: [bold]{round(avg_score or 0, 1)}[/bold]")


@cli.group()
def linkedin():
    """LinkedIn outreach pipeline commands."""


@linkedin.command("init")
def linkedin_init():
    """Initialize the linkedin_outreach table."""
    from database.db import init_db
    init_db()
    console.print("[green]OK LinkedIn outreach table ready[/green]")


@linkedin.command("compose")
@click.option("--angle", default="insight", show_default=True, help="Message angle")
@click.option("--limit", default=15, show_default=True, type=int, help="Max contacts to compose for")
def linkedin_compose(angle, limit):
    """Compose and queue LinkedIn messages for eligible contacts."""
    from agents.linkedin_agent import LinkedInAgent, DAILY_CAP
    agent = LinkedInAgent()
    if limit > DAILY_CAP:
        raise click.ClickException(
            f"--limit {limit} exceeds the daily cap of {DAILY_CAP}. "
            f"Pass --limit {DAILY_CAP} or lower."
        )
    status = agent.get_daily_status()
    sent_today = status["requests_sent_today"]
    if sent_today >= DAILY_CAP:
        raise click.ClickException(
            f"Daily cap reached: {sent_today}/{DAILY_CAP} requests already sent today. "
            f"Try again tomorrow."
        )
    contacts = agent.get_eligible_contacts(limit=limit)
    console.print(f"[blue]Composing for {len(contacts)} contacts...[/blue]")
    queued = agent.queue_for_send(contacts, angle=angle)
    console.print(f"[green]OK Queued: {queued} rows[/green]")


@linkedin.command("export-daily")
@click.option("--filepath", default="LinkedIn_Daily_Send.xlsx", show_default=True, help="Output file path")
def linkedin_export_daily(filepath):
    """Export queued outreach rows to Excel for sending."""
    from agents.linkedin_agent import LinkedInAgent
    agent = LinkedInAgent()
    count = agent.export_daily_send_list(filepath=filepath)
    console.print(f"[green]OK Exported {count} rows to {filepath}[/green]")


@linkedin.command("mark-sent")
@click.option("--id", "outreach_id", required=True, type=int, help="linkedin_outreach row ID")
def linkedin_mark_sent(outreach_id):
    """Mark a queued outreach row as request_sent."""
    from agents.linkedin_agent import LinkedInAgent
    agent = LinkedInAgent()
    updated = agent.mark_sent(outreach_id)
    if updated:
        console.print(f"[green]OK Row {outreach_id} → request_sent[/green]")
    else:
        console.print(f"[yellow]Row {outreach_id} not updated (wrong status or ID not found)[/yellow]")


@linkedin.command("mark-accepted")
@click.option("--id", "outreach_id", required=True, type=int, help="linkedin_outreach row ID")
def linkedin_mark_accepted(outreach_id):
    """Mark a request_sent row as accepted."""
    from agents.linkedin_agent import LinkedInAgent
    agent = LinkedInAgent()
    updated = agent.mark_accepted(outreach_id)
    if updated:
        console.print(f"[green]OK Row {outreach_id} → accepted[/green]")
    else:
        console.print(f"[yellow]Row {outreach_id} not updated (wrong status or ID not found)[/yellow]")


@linkedin.command("mark-dm-sent")
@click.option("--id", "outreach_id", required=True, type=int, help="linkedin_outreach row ID")
def linkedin_mark_dm_sent(outreach_id):
    """Mark an accepted row's first DM as sent."""
    from agents.linkedin_agent import LinkedInAgent
    agent = LinkedInAgent()
    updated = agent.mark_first_dm_sent(outreach_id)
    if updated:
        console.print(f"[green]OK Row {outreach_id} → dm_sent (followup_1 due in 4 days)[/green]")
    else:
        console.print(f"[yellow]Row {outreach_id} not updated (wrong status or ID not found)[/yellow]")


@linkedin.command("log-reply")
@click.option("--id", "outreach_id", required=True, type=int, help="linkedin_outreach row ID")
@click.option("--classification", required=True, type=str, help="Reply classification")
@click.option("--excerpt", default="", help="Short excerpt of the reply")
def linkedin_log_reply(outreach_id, classification, excerpt):
    """Log a reply and classify it."""
    from agents.linkedin_agent import LinkedInAgent
    agent = LinkedInAgent()
    try:
        updated = agent.log_reply(outreach_id, classification, excerpt)
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        return
    if updated:
        console.print(f"[green]OK Row {outreach_id} → replied ({classification})[/green]")
    else:
        console.print(f"[yellow]Row {outreach_id} not updated (already replied/closed or ID not found)[/yellow]")


@linkedin.command("daily-status")
def linkedin_daily_status():
    """Show a snapshot of the LinkedIn outreach pipeline."""
    from agents.linkedin_agent import LinkedInAgent
    import json
    agent = LinkedInAgent()
    status = agent.get_daily_status()

    table = Table(title="LinkedIn Pipeline Status")
    table.add_column("Status", style="cyan")
    table.add_column("Count", style="magenta", justify="right")
    for s, cnt in status["status_counts"].items():
        table.add_row(s, str(cnt))
    console.print(table)

    console.print(f"\nRequests sent today: [bold]{status['requests_sent_today']}[/bold] / {status['daily_cap']} (remaining: {status['remaining_today']})")

    if status["followups_due_today"]:
        console.print("\n[yellow]Follow-ups due today:[/yellow]")
        for action, cnt in status["followups_due_today"].items():
            console.print(f"  {action}: {cnt}")

    console.print(f"\nReplies awaiting action: [bold]{status['replies_awaiting_action']}[/bold]")

    if status["reply_breakdown_30d"]:
        console.print("\n[blue]Reply breakdown (last 30 days):[/blue]")
        for classification, cnt in status["reply_breakdown_30d"].items():
            console.print(f"  {classification}: {cnt}")


if __name__ == "__main__":
    cli()
