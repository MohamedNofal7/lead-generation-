"""
Pipeline Scheduler — APScheduler-based orchestrator that runs the full
scrape → enrich → research pipeline on a configurable cadence.
"""
from datetime import datetime
from loguru import logger
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from config.settings import settings
from agents.scraper_agent import ScraperAgent
from agents.enrichment_agent import EnrichmentAgent
from agents.research_agent import ResearchAgent
from reports.weekly_report import WeeklyReportGenerator


def run_scrape_pipeline():
    logger.info("=== Pipeline: SCRAPE phase starting ===")
    try:
        agent = ScraperAgent()
        result = agent.run()
        logger.info(f"Scrape complete: {result}")
    except Exception as exc:
        logger.error(f"Scrape phase failed: {exc}")


def run_enrich_pipeline():
    logger.info("=== Pipeline: ENRICH phase starting ===")
    try:
        agent = EnrichmentAgent()
        result = agent.run()
        agent.close()
        logger.info(f"Enrich complete: {result}")
    except Exception as exc:
        logger.error(f"Enrich phase failed: {exc}")


def run_research_pipeline():
    logger.info("=== Pipeline: RESEARCH phase starting ===")
    try:
        agent = ResearchAgent()
        result = agent.run(limit=20)
        logger.info(f"Research complete: {result}")
    except Exception as exc:
        logger.error(f"Research phase failed: {exc}")


def run_full_pipeline():
    logger.info("=== Full pipeline run starting ===")
    run_scrape_pipeline()
    run_enrich_pipeline()
    run_research_pipeline()
    logger.info("=== Full pipeline run complete ===")


def run_weekly_report():
    logger.info("=== Generating weekly report ===")
    try:
        gen = WeeklyReportGenerator()
        path = gen.generate()
        gen.send_by_email(path)
        logger.info(f"Weekly report saved to {path}")
    except Exception as exc:
        logger.error(f"Weekly report failed: {exc}")


class PipelineScheduler:
    def __init__(self, blocking: bool = True):
        cls = BlockingScheduler if blocking else BackgroundScheduler
        self._scheduler = cls(timezone="UTC")

    def setup_jobs(self):
        interval_h = settings.scrape_interval_hours

        self._scheduler.add_job(
            run_full_pipeline,
            trigger=IntervalTrigger(hours=interval_h),
            id="full_pipeline",
            name="Full Lead Gen Pipeline",
            replace_existing=True,
            next_run_time=datetime.utcnow(),
        )

        self._scheduler.add_job(
            run_weekly_report,
            trigger=CronTrigger(day_of_week="mon", hour=7, minute=0),
            id="weekly_report",
            name="Weekly Lead Report",
            replace_existing=True,
        )

        logger.info(f"Scheduled: full pipeline every {interval_h}h, weekly report Mondays 07:00 UTC")

    def start(self):
        self.setup_jobs()
        logger.info("PipelineScheduler starting...")
        try:
            self._scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped.")

    def start_background(self):
        self.setup_jobs()
        self._scheduler.start()
        return self._scheduler

    def shutdown(self):
        self._scheduler.shutdown(wait=False)
