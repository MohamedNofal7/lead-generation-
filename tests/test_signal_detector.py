"""Tests for signal detection and lead scoring."""
import pytest
from enrichment.signal_detector import SignalDetector, DetectedSignal
from database.models import SignalType


@pytest.fixture
def detector():
    return SignalDetector()


def test_job_signal_detected(detector):
    raw = {
        "job_title": "Senior Software Engineer",
        "description": "We are hiring a full stack engineer",
        "source": "indeed",
        "job_url": "https://indeed.com/job/123",
    }
    signals = detector.detect(raw)
    types = [s.signal_type for s in signals]
    assert SignalType.JOB_POSTING in types


def test_no_signal_for_non_tech_role(detector):
    raw = {
        "job_title": "Office Manager",
        "description": "Manage day-to-day office operations and supplies",
        "source": "indeed",
        "job_url": "",
    }
    signals = detector.detect(raw)
    job_signals = [s for s in signals if s.signal_type == SignalType.JOB_POSTING]
    assert len(job_signals) == 0


def test_funding_signal_detected(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 150, "technologies": [], "funding_stage": "Series B"}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.FUNDING in types


def test_funding_signal_for_series_a(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 80, "technologies": [], "funding_stage": "series a"}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.FUNDING in types


def test_tech_signal_detected(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 200, "technologies": ["AWS", "Kubernetes"], "funding_stage": ""}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.TECH_ADOPTION in types


def test_no_tech_signal_without_cloud(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 200, "technologies": ["MySQL", "PHP"], "funding_stage": ""}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.TECH_ADOPTION not in types


def test_growth_signal_for_right_size(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 200, "technologies": [], "funding_stage": ""}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.EXPANSION in types


def test_no_growth_signal_for_large_company(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 50000, "technologies": [], "funding_stage": ""}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.EXPANSION not in types


def test_no_growth_signal_for_tiny_company(detector):
    raw = {"job_title": "", "description": "", "source": "", "job_url": ""}
    co = {"employee_count": 5, "technologies": [], "funding_stage": ""}
    signals = detector.detect(raw, co)
    types = [s.signal_type for s in signals]
    assert SignalType.EXPANSION not in types


def test_score_increases_with_signals(detector):
    sig1 = DetectedSignal(SignalType.JOB_POSTING, "Hiring Engineers", "Active hiring", 0.8)
    sig2 = DetectedSignal(SignalType.FUNDING, "Series B", "Funded", 0.9)
    co = {"employee_count": 200, "technologies": ["AWS"], "funding_stage": "Series A"}
    score = detector.score_lead(co, [sig1, sig2], "fintech")
    assert score > 30


def test_score_capped_at_100(detector):
    signals = [DetectedSignal(SignalType.JOB_POSTING, "t", "d", 1.0) for _ in range(20)]
    co = {"employee_count": 200, "technologies": ["AWS", "Azure", "GCP"], "funding_stage": "Series B"}
    score = detector.score_lead(co, signals, "fintech")
    assert score <= 100


def test_score_zero_for_empty(detector):
    co = {"employee_count": 0, "technologies": [], "funding_stage": ""}
    score = detector.score_lead(co, [], "unknown")
    assert score == 0.0


def test_detected_signal_fields():
    sig = DetectedSignal(
        signal_type=SignalType.FUNDING,
        title="Series C",
        description="Raised $50M",
        relevance_score=0.95,
        source="apollo",
        source_url="",
    )
    assert sig.relevance_score == 0.95
    assert sig.signal_type == SignalType.FUNDING
