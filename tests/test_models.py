"""Tests for database models and DB layer."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.models import Base, Company, Contact, Lead, Signal, ScrapeRun, LeadStatus, SignalType


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(engine)


def test_create_company(db_session):
    co = Company(name="Acme Tech", domain="acme.com", sector="fintech")
    db_session.add(co)
    db_session.commit()
    assert db_session.query(Company).count() == 1
    assert db_session.query(Company).first().name == "Acme Tech"


def test_create_lead_with_company(db_session):
    co = Company(name="Beta Corp", domain="beta.com", sector="saas")
    db_session.add(co)
    db_session.flush()
    lead = Lead(company_id=co.id, status=LeadStatus.NEW, source="indeed", sector="saas", score=45.0)
    db_session.add(lead)
    db_session.commit()

    assert db_session.query(Lead).count() == 1
    saved = db_session.query(Lead).first()
    assert saved.status == LeadStatus.NEW
    assert saved.score == 45.0


def test_lead_company_relationship(db_session):
    co = Company(name="Gamma Inc", domain="gamma.com")
    db_session.add(co)
    db_session.flush()
    lead = Lead(company_id=co.id, status=LeadStatus.QUALIFIED, score=75.0)
    db_session.add(lead)
    db_session.commit()

    fetched_lead = db_session.query(Lead).first()
    assert fetched_lead.company.name == "Gamma Inc"


def test_contact_creation(db_session):
    co = Company(name="Delta LLC", domain="delta.com")
    db_session.add(co)
    db_session.flush()
    contact = Contact(
        company_id=co.id,
        full_name="Jane Smith",
        title="CTO",
        email="jane@delta.com",
        is_decision_maker=True,
    )
    db_session.add(contact)
    db_session.commit()
    assert db_session.query(Contact).first().is_decision_maker is True


def test_signal_creation(db_session):
    co = Company(name="Epsilon Co", domain="epsilon.com")
    db_session.add(co)
    db_session.flush()
    sig = Signal(
        company_id=co.id,
        signal_type=SignalType.JOB_POSTING,
        title="Hiring: Senior Engineer",
        relevance_score=0.85,
    )
    db_session.add(sig)
    db_session.commit()
    assert db_session.query(Signal).first().signal_type == SignalType.JOB_POSTING


def test_cascade_delete(db_session):
    co = Company(name="Zeta Ltd", domain="zeta.com")
    db_session.add(co)
    db_session.flush()
    lead = Lead(company_id=co.id, status=LeadStatus.NEW)
    db_session.add(lead)
    db_session.commit()
    db_session.delete(co)
    db_session.commit()
    assert db_session.query(Lead).count() == 0


def test_lead_status_enum_values():
    assert LeadStatus.NEW.value == "NEW"
    assert LeadStatus.QUALIFIED.value == "QUALIFIED"
    assert LeadStatus.CONVERTED.value == "CONVERTED"
