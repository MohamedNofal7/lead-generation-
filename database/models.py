from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text,
    ForeignKey, JSON, Enum as SAEnum
)
from sqlalchemy.orm import relationship, DeclarativeBase
import enum


class Base(DeclarativeBase):
    pass


class LeadStatus(str, enum.Enum):
    NEW = "NEW"
    ENRICHED = "ENRICHED"
    QUALIFIED = "QUALIFIED"
    DISQUALIFIED = "DISQUALIFIED"
    CONTACTED = "CONTACTED"
    CONVERTED = "CONVERTED"


class SignalType(str, enum.Enum):
    JOB_POSTING = "job_posting"
    FUNDING = "funding"
    LEADERSHIP_CHANGE = "leadership_change"
    TECH_ADOPTION = "tech_adoption"
    EXPANSION = "expansion"
    DIGITAL_TRANSFORMATION = "digital_transformation"
    MERGER_ACQUISITION = "merger_acquisition"
    COMPLIANCE = "compliance"
    CUSTOM = "custom"


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, index=True)
    domain = Column(String(255), unique=True, index=True)
    website = Column(String(512))
    industry = Column(String(100))
    sector = Column(String(100))
    employee_count = Column(Integer)
    employee_range = Column(String(50))
    revenue = Column(String(50))
    headquarters = Column(String(255))
    country = Column(String(100))
    city = Column(String(100))
    description = Column(Text)
    technologies = Column(JSON, default=list)
    funding_stage = Column(String(50))
    total_funding = Column(String(50))
    founded_year = Column(Integer)
    linkedin_url = Column(String(512))
    apollo_id = Column(String(100), unique=True)
    icp_score = Column(Float, default=0.0)
    signal_count = Column(Integer, default=0)
    raw_data = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    contacts = relationship("Contact", back_populates="company", cascade="all, delete-orphan")
    signals = relationship("Signal", back_populates="company", cascade="all, delete-orphan")
    leads = relationship("Lead", back_populates="company", cascade="all, delete-orphan")


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    first_name = Column(String(100))
    last_name = Column(String(100))
    full_name = Column(String(200), index=True)
    title = Column(String(200))
    email = Column(String(255), index=True)
    email_verified = Column(Boolean, default=False)
    phone = Column(String(50))
    linkedin_url = Column(String(512))
    apollo_id = Column(String(100), unique=True)
    lusha_id = Column(String(100))
    seniority = Column(String(50))
    department = Column(String(100))
    is_decision_maker = Column(Boolean, default=False)
    raw_data = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    company = relationship("Company", back_populates="contacts")
    leads = relationship("Lead", back_populates="contact")


class Signal(Base):
    __tablename__ = "signals"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    signal_type = Column(SAEnum(SignalType), nullable=False)
    title = Column(String(255))
    description = Column(Text)
    source_url = Column(String(512))
    source_name = Column(String(100))
    detected_at = Column(DateTime, default=datetime.utcnow)
    relevance_score = Column(Float, default=0.0)
    # Signal engine fields
    playbook_key = Column(String(100))          # e.g. "funding_round", "growth_hiring"
    signal_category = Column(String(50))        # hiring | growth | technology | intent | organizational
    detected_value = Column(String(512))        # The specific text that triggered detection
    expires_at = Column(DateTime)               # detected_at + decay half-life days
    decayed_score = Column(Float)               # Relevance after time-decay (recomputed on read)
    raw_data = Column(JSON, default=dict)

    company = relationship("Company", back_populates="signals")


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    contact_id = Column(Integer, ForeignKey("contacts.id"))
    status = Column(SAEnum(LeadStatus), default=LeadStatus.NEW)
    score = Column(Float, default=0.0)
    source = Column(String(100))
    source_url = Column(String(512))
    sector = Column(String(100))
    notes = Column(Text)
    ai_summary = Column(Text)
    qualification_reason = Column(Text)
    urgency_tier = Column(String(20))           # HOT | WARM | COLD | NURTURE
    primary_playbook_key = Column(String(100))  # Strongest signal's playbook
    signal_stack_score = Column(Float)          # Final stacked score from SignalEngine
    assigned_to = Column(String(100))
    scrape_run_id = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    company = relationship("Company", back_populates="leads")
    contact = relationship("Contact", back_populates="leads")


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"

    id = Column(Integer, primary_key=True)
    run_id = Column(String(100), unique=True, index=True)
    source = Column(String(100))
    sector = Column(String(100))
    status = Column(String(50), default="running")
    leads_found = Column(Integer, default=0)
    leads_enriched = Column(Integer, default=0)
    leads_qualified = Column(Integer, default=0)
    errors = Column(Integer, default=0)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    error_log = Column(JSON, default=list)
    run_metadata = Column(JSON, default=dict)


class ProspectSignal(Base):
    """
    Structured buying signals sourced from external content — news, job boards,
    press releases, LinkedIn. Each row is a discrete observed signal with a
    strength rating (1–5) and the raw excerpt that triggered it.
    Distinct from the enrichment `signals` table which stores scored pipeline signals.
    """
    __tablename__ = "prospect_signals"

    id              = Column(Integer, primary_key=True)
    company_id      = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    signal_type     = Column(String(50), nullable=False, index=True)   # hiring_erp_role | expansion_news | funding_round | leadership_change | tech_stack_mention | regulatory_change
    signal_source   = Column(String(512))                              # URL or origin label
    signal_date     = Column(DateTime, index=True)                     # Date the signal occurred (not when recorded)
    signal_strength = Column(Integer)                                  # 1 (weak) – 5 (very strong)
    signal_excerpt  = Column(Text)                                     # The raw quote / snippet that triggered detection
    created_at      = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company", backref="prospect_signals")


class ApolloCredit(Base):
    __tablename__ = "apollo_credit_log"

    id = Column(Integer, primary_key=True)
    operation = Column(String(50), nullable=False)
    credits_used = Column(Integer, nullable=False)
    context = Column(String(255))
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)
