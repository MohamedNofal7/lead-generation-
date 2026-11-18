"""Tests for scrapers — unit tests with mocked HTTP."""
import pytest
from unittest.mock import patch, MagicMock
from scrapers.base_scraper import RawLead
from scrapers.indeed_scraper import IndeedScraper
from scrapers.linkedin_scraper import LinkedInScraper


INDEED_HTML = """
<div class="job_seen_beacon">
  <span class="companyName">TechCorp Inc</span>
  <h2 class="jobTitle"><a href="/viewjob?jk=abc123">Senior Python Engineer</a></h2>
  <div class="companyLocation">New York, NY</div>
  <div class="job-snippet">We use Python, AWS, Docker and Kubernetes in our stack.</div>
</div>
<div class="job_seen_beacon">
  <span class="companyName">FinStart LLC</span>
  <h2 class="jobTitle"><a href="/viewjob?jk=def456">Full Stack Developer</a></h2>
  <div class="companyLocation">San Francisco, CA</div>
  <div class="job-snippet">React, Node.js, PostgreSQL experience required.</div>
</div>
"""

LINKEDIN_HTML = """
<li>
  <div class="base-search-card__subtitle"><a class="job-search-card__company-name">HealthTech Co</a></div>
  <h3 class="job-search-card__title">DevOps Engineer</h3>
  <span class="job-search-card__location">Boston, MA</span>
  <a class="base-card__full-link" href="https://linkedin.com/jobs/view/123">View</a>
</li>
"""


@patch("httpx.Client.get")
def test_indeed_scraper_parses_companies(mock_get):
    mock_resp = MagicMock()
    mock_resp.text = INDEED_HTML
    mock_resp.raise_for_status = MagicMock()
    mock_get.return_value = mock_resp

    scraper = IndeedScraper()
    leads = scraper.scrape("fintech", ["fintech"], max_results=5)

    assert len(leads) >= 1
    names = [l.company_name for l in leads]
    assert "TechCorp Inc" in names


@patch("httpx.Client.get")
def test_indeed_scraper_extracts_technologies(mock_get):
    mock_resp = MagicMock()
    mock_resp.text = INDEED_HTML
    mock_resp.raise_for_status = MagicMock()
    mock_get.return_value = mock_resp

    scraper = IndeedScraper()
    leads = scraper.scrape("fintech", ["fintech"], max_results=5)
    tech_corp_lead = next((l for l in leads if l.company_name == "TechCorp Inc"), None)
    assert tech_corp_lead is not None
    assert any(t in tech_corp_lead.technologies for t in ["Python", "AWS", "Docker", "Kubernetes"])


@patch("httpx.Client.get")
def test_indeed_deduplicates_companies(mock_get):
    doubled_html = INDEED_HTML + INDEED_HTML
    mock_resp = MagicMock()
    mock_resp.text = doubled_html
    mock_resp.raise_for_status = MagicMock()
    mock_get.return_value = mock_resp

    scraper = IndeedScraper()
    leads = scraper.scrape("fintech", ["fintech"], max_results=50)
    names = [l.company_name for l in leads]
    assert len(names) == len(set(names)), "Duplicate companies found"


def test_raw_lead_dataclass():
    lead = RawLead(
        company_name="Test Co",
        source="indeed",
        source_url="https://indeed.com/job/1",
        sector="saas",
        technologies=["Python", "AWS"],
    )
    assert lead.company_name == "Test Co"
    assert "Python" in lead.technologies
    assert lead.raw_data == {}


def test_raw_lead_defaults():
    lead = RawLead(company_name="Minimal Co", source="test", source_url="https://test.com")
    assert lead.sector == ""
    assert lead.technologies == []
    assert lead.description == ""


def test_scraper_source_name():
    scraper = IndeedScraper()
    assert scraper.name == "indeed"
    scraper2 = LinkedInScraper()
    assert scraper2.name == "linkedin"


def test_raw_lead_all_fields():
    lead = RawLead(
        company_name="Full Co",
        source="glassdoor",
        source_url="https://glassdoor.com/job/1",
        sector="healthtech",
        job_title="Backend Engineer",
        job_url="https://glassdoor.com/job/1",
        location="Austin, TX",
        company_size="201-500",
        description="Python shop with AWS",
        technologies=["Python"],
        raw_data={"keyword": "healthtech"},
    )
    assert lead.location == "Austin, TX"
    assert lead.job_title == "Backend Engineer"
    assert lead.raw_data["keyword"] == "healthtech"
