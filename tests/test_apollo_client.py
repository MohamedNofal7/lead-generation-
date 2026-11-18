"""Tests for Apollo client — mocked API responses."""
import pytest
from unittest.mock import patch, MagicMock
from enrichment.apollo_client import ApolloClient, EnrichedCompany, EnrichedContact

MOCK_ORG = {
    "id": "apollo-123",
    "name": "Acme Technologies",
    "primary_domain": "acme.com",
    "industry": "Software",
    "estimated_num_employees": 250,
    "city": "Austin",
    "country": "United States",
    "short_description": "B2B SaaS platform",
    "latest_funding_stage": "Series B",
    "total_funding": "15000000",
    "founded_year": 2018,
    "linkedin_url": "https://linkedin.com/company/acme-tech",
    "website_url": "https://acme.com",
    "current_technologies": [{"name": "AWS"}, {"name": "React"}, {"name": "Python"}],
}

MOCK_PERSON = {
    "id": "person-456",
    "first_name": "Alice",
    "last_name": "Johnson",
    "name": "Alice Johnson",
    "title": "CTO",
    "email": "alice@acme.com",
    "email_status": "verified",
    "sanitized_phone": "+15551234567",
    "linkedin_url": "https://linkedin.com/in/alice",
    "seniority": "c_suite",
    "departments": ["engineering"],
}


@patch.object(ApolloClient, "_post")
def test_enrich_company_success(mock_post):
    mock_post.return_value = {"organization": MOCK_ORG}
    client = ApolloClient(api_key="test-key")
    result = client.enrich_company(domain="acme.com")

    assert isinstance(result, EnrichedCompany)
    assert result.name == "Acme Technologies"
    assert result.domain == "acme.com"
    assert result.employee_count == 250
    assert "AWS" in result.technologies


@patch.object(ApolloClient, "_post")
def test_enrich_company_returns_none_on_empty(mock_post):
    mock_post.return_value = {"organization": None}
    client = ApolloClient(api_key="test-key")
    result = client.enrich_company(domain="notfound.com")
    assert result is None


@patch.object(ApolloClient, "_post")
def test_search_people_success(mock_post):
    mock_post.return_value = {"people": [MOCK_PERSON]}
    client = ApolloClient(api_key="test-key")
    contacts = client.search_people(domain="acme.com", titles=["CTO"])

    assert len(contacts) == 1
    assert contacts[0].full_name == "Alice Johnson"
    assert contacts[0].email == "alice@acme.com"
    assert contacts[0].email_verified is True


@patch.object(ApolloClient, "_post")
def test_search_people_returns_empty_on_error(mock_post):
    mock_post.side_effect = Exception("API error")
    client = ApolloClient(api_key="test-key")
    contacts = client.search_people(domain="acme.com")
    assert contacts == []


def test_employee_range_mapping():
    assert ApolloClient._employee_range(5) == "1-10"
    assert ApolloClient._employee_range(50) == "11-50"
    assert ApolloClient._employee_range(200) == "51-200"
    assert ApolloClient._employee_range(500) == "201-500"
    assert ApolloClient._employee_range(1000) == "501-1000"
    assert ApolloClient._employee_range(5000) == "1001-5000"
    assert ApolloClient._employee_range(10000) == "5001+"
    assert ApolloClient._employee_range(0) == ""


@patch.object(ApolloClient, "_post")
def test_bulk_enrich(mock_post):
    mock_post.return_value = {"organizations": [MOCK_ORG, MOCK_ORG]}
    client = ApolloClient(api_key="test-key")
    results = client.bulk_enrich_companies(["acme.com", "beta.com"])
    assert len(results) == 2
    assert all(isinstance(r, EnrichedCompany) for r in results)
