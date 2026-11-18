from .base_scraper import BaseScraper, RawLead
from .apollo_scraper import ApolloScraper
from .lusha_scraper import LushaScraper
from .linkedin_scraper import LinkedInScraper
from .dubai_chamber_scraper import DubaiChamberScraper
from .abudhabi_chamber_scraper import AbuDhabiChamberScraper
from .zawya_scraper import ZawyaScraper
from .gulfood_scraper import GulfoodScraper
from .big5_scraper import Big5Scraper

SCRAPER_REGISTRY = {
    # API-based (preferred — require API keys)
    "apollo": ApolloScraper,
    "lusha": LushaScraper,
    # UAE business directories
    "dubai_chamber": DubaiChamberScraper,
    "abudhabi_chamber": AbuDhabiChamberScraper,
    "zawya": ZawyaScraper,
    # UAE trade show exhibitors
    "gulfood": GulfoodScraper,
    "big5": Big5Scraper,
    # Social/professional
    "linkedin": LinkedInScraper,
}

__all__ = [
    "BaseScraper", "RawLead",
    "ApolloScraper", "LushaScraper", "LinkedInScraper",
    "DubaiChamberScraper", "AbuDhabiChamberScraper",
    "ZawyaScraper", "GulfoodScraper", "Big5Scraper",
    "SCRAPER_REGISTRY",
]
