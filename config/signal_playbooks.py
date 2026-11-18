"""
Buying signal playbooks inspired by Polluxa-style intent signal prospecting.
Each playbook defines: detection keywords, urgency weight, decay half-life,
outreach angle, and opening line templates for Claude to personalise.
"""
from dataclasses import dataclass, field


@dataclass
class SignalPlaybook:
    key: str
    category: str           # hiring | growth | technology | intent | organizational
    display_name: str
    description: str
    base_weight: float      # 0.0–1.0 relevance; multiplied by 20 in scoring
    decay_days: int         # half-life: signal loses 50 % relevance after N days
    detection_keywords: list[str]
    outreach_angle: str     # one-sentence framing for the sales rep
    opening_templates: list[str]  # candidate lines for Claude to adapt


PLAYBOOKS: dict[str, SignalPlaybook] = {

    "growth_hiring": SignalPlaybook(
        key="growth_hiring",
        category="hiring",
        display_name="Systematic Tech Hiring",
        description="Company is opening multiple tech roles — scaling engineering or IT.",
        base_weight=0.85,
        decay_days=21,
        detection_keywords=[
            "software engineer", "senior engineer", "tech lead", "engineering manager",
            "full stack", "backend", "frontend", "devops", "cloud architect",
            "data engineer", "machine learning", "platform engineer",
            "it director", "it manager", "systems administrator",
        ],
        outreach_angle="They're scaling their tech team — offer staff augmentation or specialist sourcing.",
        opening_templates=[
            "Noticed you're building out your engineering team — we place tech talent in {sector} companies across the UAE.",
            "Saw the recent tech hiring push — many {sector} companies struggle to find senior engineers locally.",
        ],
    ),

    "agri_aqua_hiring": SignalPlaybook(
        key="agri_aqua_hiring",
        category="hiring",
        display_name="Agri / Aqua Operations Hiring",
        description="Hiring for operations or supply chain roles — ERP/traceability opportunity.",
        base_weight=0.75,
        decay_days=28,
        detection_keywords=[
            "farm manager", "aquaculture manager", "operations manager", "supply chain",
            "erp", "it manager", "digital transformation", "smart farming",
            "iot", "traceability", "cold chain", "food processing",
            "harvest manager", "logistics coordinator",
        ],
        outreach_angle="Operations hiring signals a need for ERP or supply chain systems — Dynamics 365 fit.",
        opening_templates=[
            "We saw you're building your operations team — we've helped similar {sector} businesses implement ERP systems.",
            "As you scale your operations, Dynamics 365 can connect your supply chain end-to-end.",
        ],
    ),

    "funding_round": SignalPlaybook(
        key="funding_round",
        category="growth",
        display_name="Recent Funding Round",
        description="Company has received significant external funding.",
        base_weight=0.90,
        decay_days=60,
        detection_keywords=["series a", "series b", "series c", "seed", "growth", "raised", "venture"],
        outreach_angle="Fresh capital means budget for IT infrastructure — reach out before it's allocated.",
        opening_templates=[
            "Congrats on the recent funding — companies at your stage often use this to modernise IT infrastructure.",
            "With your new round, now's the time to get your ERP and systems in order before you scale.",
        ],
    ),

    "leadership_change": SignalPlaybook(
        key="leadership_change",
        category="organizational",
        display_name="New Executive Hire",
        description="New CTO, CIO, CDO, or CEO hired — likely to reassess technology vendors.",
        base_weight=0.88,
        decay_days=45,
        detection_keywords=[
            "new cto", "new cio", "new cdo", "new ceo", "joins as", "appointed",
            "named chief", "head of technology", "chief digital officer",
            "vp engineering hired", "director of it appointed",
        ],
        outreach_angle="New executive = vendor review window — get in early before the IT roadmap is set.",
        opening_templates=[
            "With new leadership often comes a fresh look at IT systems — we'd love to share what we've built for similar companies.",
            "New executives typically review their tech stack in the first 90 days — would love to connect early.",
        ],
    ),

    "digital_transformation": SignalPlaybook(
        key="digital_transformation",
        category="intent",
        display_name="Digital Transformation Initiative",
        description="Company is explicitly pursuing digital transformation or system modernisation.",
        base_weight=0.82,
        decay_days=90,
        detection_keywords=[
            "digital transformation", "technology modernisation", "modernization", "digitisation",
            "going digital", "digital initiative", "erp rollout", "system overhaul",
            "legacy replacement", "cloud migration", "platform rebuild", "digital strategy",
        ],
        outreach_angle="They've committed to digital transformation — position Pioneers as the implementation partner.",
        opening_templates=[
            "We specialise in helping {sector} companies navigate ERP implementation and digital transformation.",
            "Your digital transformation initiative aligns with what we've done for {reference_client} — would love to compare notes.",
        ],
    ),

    "geographic_expansion": SignalPlaybook(
        key="geographic_expansion",
        category="growth",
        display_name="Geographic Expansion",
        description="Company is opening new offices, entering new markets, or expanding regionally.",
        base_weight=0.78,
        decay_days=60,
        detection_keywords=[
            "new office", "expanding to", "entering the", "regional expansion",
            "new market", "opening in", "launched in", "presence in",
            "uae office", "gcc expansion", "middle east launch", "new branch",
        ],
        outreach_angle="Geographic expansion means multi-entity IT needs — ERP and shared services fit.",
        opening_templates=[
            "Expanding to new markets creates IT integration challenges — we've helped companies set up multi-entity ERP in the UAE.",
            "Congrats on the regional expansion — aligning your IT systems early saves pain later.",
        ],
    ),

    "merger_acquisition": SignalPlaybook(
        key="merger_acquisition",
        category="organizational",
        display_name="Merger or Acquisition",
        description="Company has completed or announced an M&A event — system integration urgently needed.",
        base_weight=0.85,
        decay_days=90,
        detection_keywords=[
            "acquisition", "merger", "acquires", "acquired by", "joint venture",
            "strategic partnership", "takeover", "merging with", "integration of",
            "newly merged", "combined entity",
        ],
        outreach_angle="M&A creates urgent need to integrate systems — ERP consolidation is a natural entry point.",
        opening_templates=[
            "M&A always brings system integration challenges — we specialise in consolidating ERP environments.",
            "Saw the recent acquisition — integrating the two companies' IT is usually the biggest hurdle.",
        ],
    ),

    "tech_stack_migration": SignalPlaybook(
        key="tech_stack_migration",
        category="technology",
        display_name="Tech Stack Migration",
        description="Company is migrating off a legacy system or moving to cloud.",
        base_weight=0.80,
        decay_days=60,
        detection_keywords=[
            "migrating to cloud", "moving to aws", "moving to azure", "cloud migration",
            "replacing legacy", "off-premise to cloud", "erp migration", "sap migration",
            "oracle migration", "moving away from", "replatforming", "system migration",
        ],
        outreach_angle="Mid-migration is the best moment to propose a modern ERP alongside the cloud move.",
        opening_templates=[
            "Cloud migrations are a great time to modernise your ERP at the same time — we've done this for {reference_client}.",
            "Many companies moving to Azure also use it as an opportunity to upgrade to Dynamics 365.",
        ],
    ),

    "cloud_adoption": SignalPlaybook(
        key="cloud_adoption",
        category="technology",
        display_name="Cloud Infrastructure Detected",
        description="Company uses AWS, Azure, or GCP — indicates a modern IT posture.",
        base_weight=0.70,
        decay_days=180,
        detection_keywords=["aws", "azure", "gcp", "google cloud", "cloud native"],
        outreach_angle="Cloud-native stack is a natural fit for Dynamics 365 — highlight the Azure integration story.",
        opening_templates=[
            "Your Azure infrastructure pairs naturally with Dynamics 365 — there's a tight integration story here.",
            "Cloud-native companies often find ERP migration faster than expected — worth a conversation.",
        ],
    ),

    "compliance_requirement": SignalPlaybook(
        key="compliance_requirement",
        category="intent",
        display_name="Regulatory / Compliance Driver",
        description="New regulation or compliance requirement is driving IT investment.",
        base_weight=0.83,
        decay_days=120,
        detection_keywords=[
            "compliance", "regulation", "regulatory", "iso 27001", "soc 2", "gdpr",
            "uae data law", "vat compliance", "food safety", "haccp", "fda", "audit",
            "certification required", "mandatory reporting", "traceability requirement",
        ],
        outreach_angle="Compliance deadlines create non-negotiable IT spend — ERP and traceability are key.",
        opening_templates=[
            "With new compliance requirements, ERP with built-in audit and traceability modules is essential.",
            "We've helped companies meet regulatory requirements using Dynamics 365 — worth seeing how it applies.",
        ],
    ),

    "growth_stage": SignalPlaybook(
        key="growth_stage",
        category="growth",
        display_name="Growth-Stage Headcount",
        description="Company headcount is in the 50–500 range — prime IT modernisation window.",
        base_weight=0.72,
        decay_days=180,
        detection_keywords=[],  # Detected via employee_count, not keywords
        outreach_angle="50–500 employees is where companies outgrow spreadsheets and need proper ERP.",
        opening_templates=[
            "Companies at your growth stage typically hit the ERP inflection point — it's the right time to evaluate.",
            "At {employee_count} employees, manual processes start to slow you down — ERP pays back fast.",
        ],
    ),
}

URGENCY_TIERS: dict[str, dict] = {
    "HOT":     {"min_score": 80, "label": "Hot",     "color": "#e53e3e", "priority": 1},
    "WARM":    {"min_score": 55, "label": "Warm",    "color": "#dd6b20", "priority": 2},
    "COLD":    {"min_score": 30, "label": "Cold",    "color": "#3182ce", "priority": 3},
    "NURTURE": {"min_score":  0, "label": "Nurture", "color": "#718096", "priority": 4},
}

STACKING_MULTIPLIERS: dict[int, float] = {
    1: 1.0,
    2: 1.2,
    3: 1.5,
    4: 1.75,
}
DEFAULT_STACKING = 2.0  # 5+ co-occurring signals
