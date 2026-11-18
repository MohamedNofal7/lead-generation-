"""
Standalone test — runs the Dubai Chamber scraper and prints the first 5 results.

Usage:
    python test_single_scraper.py
"""
import sys
from loguru import logger

logger.remove()
logger.add(
    sys.stdout,
    level="DEBUG",
    format="<green>{time:HH:mm:ss}</green> | <level>{level:<8}</level> | {message}",
    colorize=True,
)

from scrapers.dubai_chamber import DubaiChamberScraper


def main():
    sector = "food"
    keywords = ["food processing", "beverage", "FMCG"]
    max_results = 10

    logger.info(f"sector={sector!r}  keywords={keywords}  max={max_results}")

    with DubaiChamberScraper() as scraper:
        results = scraper.scrape(sector=sector, keywords=keywords, max_results=max_results)

    if not results:
        logger.error("Scraper returned 0 results — check the DEBUG output above for clues.")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"  Dubai Chamber — {len(results)} result(s), showing first {min(5, len(results))}")
    print(f"{'='*60}")
    for i, c in enumerate(results[:5], 1):
        print(f"\n[{i}] {c.name}")
        print(f"    website  : {c.website or '—'}")
        print(f"    city     : {c.city or '—'}")
        print(f"    sector   : {c.sector or '—'}")
        print(f"    source   : {c.source_url}")


if __name__ == "__main__":
    main()
