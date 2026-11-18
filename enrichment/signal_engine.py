"""
Signal Engine — Polluxa-inspired structured buying signal system.

Detects 11 signal types, applies exponential time-decay, stacks co-occurring
signals, assigns urgency tiers (HOT/WARM/COLD/NURTURE), and maps each lead
to the strongest outreach playbook.

Replaces the basic SignalDetector. The old class is kept as a thin shim in
signal_detector.py for backward compatibility.
"""
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from database.models import SignalType
from config.signal_playbooks import (
    PLAYBOOKS, URGENCY_TIERS, STACKING_MULTIPLIERS, DEFAULT_STACKING, SignalPlaybook
)
from config.sectors import ICP_CRITERIA


# Maps playbook key → SignalType enum value stored in the DB
SIGNAL_TYPE_MAP: dict[str, SignalType] = {
    "growth_hiring":        SignalType.JOB_POSTING,
    "agri_aqua_hiring":     SignalType.JOB_POSTING,
    "funding_round":        SignalType.FUNDING,
    "leadership_change":    SignalType.LEADERSHIP_CHANGE,
    "digital_transformation": SignalType.CUSTOM,
    "geographic_expansion": SignalType.EXPANSION,
    "merger_acquisition":   SignalType.CUSTOM,
    "tech_stack_migration": SignalType.TECH_ADOPTION,
    "cloud_adoption":       SignalType.TECH_ADOPTION,
    "compliance_requirement": SignalType.CUSTOM,
    "growth_stage":         SignalType.EXPANSION,
}


@dataclass
class DetectedSignal:
    """A single detected buying signal with decay metadata and playbook pointer."""
    signal_type: SignalType
    playbook_key: str
    title: str
    description: str
    relevance_score: float          # Raw score from playbook base_weight
    detected_value: str = ""        # The specific text / value that triggered detection
    source: str = ""
    source_url: str = ""
    category: str = ""              # hiring | growth | technology | intent | organizational
    expires_at: Optional[datetime] = None   # detected_at + decay_days
    decayed_score: Optional[float] = None   # Computed relevance after decay


@dataclass
class SignalSummary:
    """Aggregated signal analysis for a company at a point in time."""
    signals: list[DetectedSignal]
    raw_score: float                # Sum of decayed signal scores × 20 + ICP bonuses
    final_score: float              # raw_score × stacking_multiplier, capped at 100
    urgency_tier: str               # HOT | WARM | COLD | NURTURE
    primary_playbook_key: str       # Key of the highest-relevance signal's playbook
    signal_count: int
    stacking_multiplier: float
    has_expiring_signals: bool      # Any signal expiring within 7 days


class SignalEngine:
    """
    Detects, scores, and summarizes buying signals for a prospect company.

    Usage:
        engine = SignalEngine()
        signals = engine.detect(raw_lead_data, company_data)
        summary = engine.summarize(signals, company_data, sector)
        # summary.urgency_tier, summary.primary_playbook_key, summary.final_score
    """

    def detect(self, raw_lead_data: dict, company_data: dict | None = None) -> list[DetectedSignal]:
        """Detect all applicable buying signals. Returns deduplicated list."""
        now = datetime.utcnow()
        candidates: list[DetectedSignal] = []

        candidates.extend(self._detect_hiring(raw_lead_data, now))

        if company_data:
            candidates.extend(self._detect_funding(company_data, now))
            candidates.extend(self._detect_cloud_adoption(company_data, now))
            candidates.extend(self._detect_growth_stage(company_data, now))
            candidates.extend(self._detect_description_signals(company_data, now))

        # Deduplicate by playbook_key — keep highest relevance per type
        seen: dict[str, DetectedSignal] = {}
        for sig in candidates:
            existing = seen.get(sig.playbook_key)
            if not existing or sig.relevance_score > existing.relevance_score:
                seen[sig.playbook_key] = sig

        return list(seen.values())

    def summarize(self, signals: list[DetectedSignal], company: dict, sector: str) -> SignalSummary:
        """Compute final score, stacking multiplier, urgency tier, and primary playbook."""
        now = datetime.utcnow()

        for sig in signals:
            sig.decayed_score = self._apply_decay(sig, now)

        raw_score = self._base_score(signals, company, sector)
        stacking = self._stacking_multiplier(len(signals))
        final_score = min(round(raw_score * stacking, 1), 100.0)

        expiring = any(
            sig.expires_at and (sig.expires_at - now) < timedelta(days=7)
            for sig in signals
            if sig.expires_at
        )

        return SignalSummary(
            signals=signals,
            raw_score=round(raw_score, 1),
            final_score=final_score,
            urgency_tier=self._assign_urgency(final_score),
            primary_playbook_key=self._primary_playbook(signals),
            signal_count=len(signals),
            stacking_multiplier=stacking,
            has_expiring_signals=expiring,
        )

    def score_lead(self, company: dict, signals: list[DetectedSignal], sector: str) -> float:
        """Backward-compatible single-value score. Returns final stacked score."""
        return self.summarize(signals, company, sector).final_score

    # ── Detection helpers ────────────────────────────────────────────────────

    def _detect_hiring(self, data: dict, now: datetime) -> list[DetectedSignal]:
        combined = (
            (data.get("job_title", "") or "") + " " +
            (data.get("description", "") or "")
        ).lower().strip()
        if not combined:
            return []

        for key in ("growth_hiring", "agri_aqua_hiring"):
            pb = PLAYBOOKS[key]
            matched = next((kw for kw in pb.detection_keywords if kw in combined), None)
            if matched:
                return [self._make_signal(
                    pb, key, now,
                    title=f"Hiring: {data.get('job_title', matched.title())}",
                    description=f"Actively recruiting for {matched} role — signals IT / ops investment",
                    detected_value=matched,
                    source=data.get("source", ""),
                    source_url=data.get("job_url", ""),
                )]
        return []

    def _detect_funding(self, company: dict, now: datetime) -> list[DetectedSignal]:
        stage = (company.get("funding_stage", "") or "").lower()
        pb = PLAYBOOKS["funding_round"]
        matched = next((kw for kw in pb.detection_keywords if kw in stage), None)
        if matched:
            return [self._make_signal(
                pb, "funding_round", now,
                title=f"Funded: {stage.title()}",
                description=f"Received {stage.title()} funding — budget available for IT investment",
                detected_value=stage,
                source="apollo",
            )]
        return []

    def _detect_cloud_adoption(self, company: dict, now: datetime) -> list[DetectedSignal]:
        techs = [t.lower() for t in (company.get("technologies", []) or [])]
        pb = PLAYBOOKS["cloud_adoption"]
        matched = [kw for kw in pb.detection_keywords if kw in techs]
        if matched:
            labels = ", ".join(t.upper() for t in matched[:3])
            return [self._make_signal(
                pb, "cloud_adoption", now,
                title=f"Cloud-Native: {labels}",
                description=f"Running on cloud infrastructure: {labels}",
                detected_value=", ".join(matched),
                source="apollo",
            )]
        return []

    def _detect_growth_stage(self, company: dict, now: datetime) -> list[DetectedSignal]:
        count = company.get("employee_count", 0) or 0
        if 50 <= count <= 500:
            pb = PLAYBOOKS["growth_stage"]
            return [self._make_signal(
                pb, "growth_stage", now,
                title=f"Growth Stage: {count} employees",
                description=f"{count} employees — prime window for ERP and IT modernisation",
                detected_value=str(count),
                source="apollo",
            )]
        return []

    def _detect_description_signals(self, company: dict, now: datetime) -> list[DetectedSignal]:
        """Scan company description for high-intent signals (DX, M&A, compliance, expansion)."""
        description = (company.get("description", "") or "").lower()
        if not description:
            return []

        signals = []
        intent_keys = [
            "digital_transformation", "geographic_expansion",
            "merger_acquisition", "tech_stack_migration",
            "compliance_requirement", "leadership_change",
        ]
        for key in intent_keys:
            pb = PLAYBOOKS[key]
            matched = next((kw for kw in pb.detection_keywords if kw in description), None)
            if matched:
                signals.append(self._make_signal(
                    pb, key, now,
                    title=f"{pb.display_name} Detected",
                    description=f'Signal in company description: "{matched}"',
                    detected_value=matched,
                    source="apollo",
                ))
        return signals

    # ── Scoring helpers ──────────────────────────────────────────────────────

    def _base_score(self, signals: list[DetectedSignal], company: dict, sector: str) -> float:
        score = 0.0

        for sig in signals:
            effective = sig.decayed_score if sig.decayed_score is not None else sig.relevance_score
            score += effective * 20

        count = company.get("employee_count", 0) or 0
        if ICP_CRITERIA["min_employees"] <= count <= ICP_CRITERIA["max_employees"]:
            score += 15

        techs = set(company.get("technologies", []) or [])
        matches = techs.intersection(set(ICP_CRITERIA["technologies"]))
        score += len(matches) * 3

        if sector in ("fintech", "healthtech", "saas", "agri_aqua"):
            score += 10

        return score

    def _apply_decay(self, sig: DetectedSignal, now: datetime) -> float:
        """Exponential decay: base_weight × 0.5^(days_elapsed / half_life)."""
        pb = PLAYBOOKS.get(sig.playbook_key)
        if not pb or not sig.expires_at:
            return sig.relevance_score
        detected_at = sig.expires_at - timedelta(days=pb.decay_days)
        days_elapsed = max((now - detected_at).days, 0)
        decay_factor = math.pow(0.5, days_elapsed / pb.decay_days)
        return round(sig.relevance_score * decay_factor, 3)

    def _stacking_multiplier(self, n: int) -> float:
        return STACKING_MULTIPLIERS.get(n, DEFAULT_STACKING)

    def _assign_urgency(self, score: float) -> str:
        for tier, cfg in URGENCY_TIERS.items():
            if score >= cfg["min_score"]:
                return tier
        return "NURTURE"

    def _primary_playbook(self, signals: list[DetectedSignal]) -> str:
        if not signals:
            return ""
        best = max(signals, key=lambda s: s.decayed_score if s.decayed_score is not None else s.relevance_score)
        return best.playbook_key

    def _make_signal(
        self,
        pb: SignalPlaybook,
        key: str,
        now: datetime,
        title: str,
        description: str,
        detected_value: str = "",
        source: str = "",
        source_url: str = "",
    ) -> DetectedSignal:
        return DetectedSignal(
            signal_type=SIGNAL_TYPE_MAP.get(key, SignalType.CUSTOM),
            playbook_key=key,
            title=title,
            description=description,
            relevance_score=pb.base_weight,
            detected_value=detected_value,
            source=source,
            source_url=source_url,
            category=pb.category,
            expires_at=now + timedelta(days=pb.decay_days),
        )
