"""
Target sectors and company profiles for Pioneers IT lead generation.
Focuses on companies likely to need IT services, staffing, or digital transformation.
"""

TARGET_SECTORS = {
    "fintech": {
        "keywords": ["fintech", "financial technology", "digital banking", "payment solutions", "insurtech"],
        "titles": ["CTO", "VP Engineering", "Head of Technology", "Director of IT", "Chief Digital Officer"],
        "company_size": ["51-200", "201-500", "501-1000", "1001-5000"],
        "signals": ["hiring engineers", "digital transformation", "cloud migration", "scaling tech team"],
    },
    "healthtech": {
        "keywords": ["healthtech", "health technology", "digital health", "medtech", "telemedicine", "EHR"],
        "titles": ["CTO", "VP Technology", "Director of Engineering", "Chief Information Officer", "Head of IT"],
        "company_size": ["51-200", "201-500", "501-1000"],
        "signals": ["HIPAA compliance", "hiring developers", "platform modernization", "cloud adoption"],
    },
    "ecommerce": {
        "keywords": ["ecommerce", "e-commerce", "online retail", "marketplace", "DTC", "direct to consumer"],
        "titles": ["CTO", "VP Engineering", "Head of Technology", "Director of Digital", "Chief Technology Officer"],
        "company_size": ["51-200", "201-500", "501-1000", "1001-5000"],
        "signals": ["platform migration", "hiring tech", "scaling infrastructure", "replatforming"],
    },
    "saas": {
        "keywords": ["SaaS", "software as a service", "cloud software", "B2B software", "enterprise software"],
        "titles": ["CTO", "VP Engineering", "Engineering Manager", "Director of Engineering", "Head of Product"],
        "company_size": ["11-50", "51-200", "201-500"],
        "signals": ["Series A", "Series B", "hiring engineers", "product expansion", "new funding"],
    },
    "logistics": {
        "keywords": ["logistics", "supply chain", "freight", "last-mile delivery", "warehouse management"],
        "titles": ["CTO", "VP Technology", "Director of IT", "Head of Digital", "Chief Information Officer"],
        "company_size": ["201-500", "501-1000", "1001-5000"],
        "signals": ["digital transformation", "tech modernization", "automation", "hiring IT"],
    },
    "real_estate_tech": {
        "keywords": ["proptech", "real estate technology", "property management software", "real estate platform"],
        "titles": ["CTO", "VP Engineering", "Head of Technology", "Director of Product"],
        "company_size": ["11-50", "51-200", "201-500"],
        "signals": ["Series A", "Series B", "hiring tech", "platform launch"],
    },
    "edtech": {
        "keywords": ["edtech", "education technology", "e-learning", "online education", "learning management"],
        "titles": ["CTO", "VP Engineering", "Director of Technology", "Head of IT", "Chief Product Officer"],
        "company_size": ["51-200", "201-500", "501-1000"],
        "signals": ["platform scaling", "hiring developers", "new product", "expansion"],
    },
    "cybersecurity": {
        "keywords": ["cybersecurity", "information security", "network security", "cloud security", "zero trust"],
        "titles": ["CISO", "VP Security", "Director of Security", "CTO", "Head of Cybersecurity"],
        "company_size": ["51-200", "201-500", "501-1000"],
        "signals": ["compliance initiative", "SOC 2", "ISO 27001", "hiring security engineers"],
    },
    "agri_aqua": {
        "keywords": [
            "agriculture", "agri", "aquaculture", "aqua", "fisheries", "farming",
            "food production", "agribusiness", "hydroponics", "vertical farming",
            "food processing", "livestock", "poultry", "dairy", "horticulture",
        ],
        "titles": [
            "CEO", "Managing Director", "General Manager", "COO",
            "Operations Manager", "IT Manager", "Head of IT", "CTO",
            "Director of Operations", "Finance Director", "CFO",
        ],
        "company_size": ["11-50", "51-200", "201-500", "501-1000", "1001-5000"],
        "signals": [
            "digital transformation", "ERP implementation", "supply chain automation",
            "tech modernization", "hiring IT", "smart farming", "IoT adoption",
            "traceability system", "cold chain management",
        ],
    },
}

ICP_CRITERIA = {
    "min_employees": 50,
    "max_employees": 5000,
    "technologies": ["AWS", "Azure", "GCP", "Kubernetes", "React", "Node.js", "Python", "Java", "Microservices"],
    "funding_stages": ["Series A", "Series B", "Series C", "Growth"],
    "geographies": ["United States", "United Kingdom", "Canada", "Australia", "UAE"],
    "exclude_industries": ["government", "non-profit", "education (K-12)"],
}

BUYING_SIGNALS = [
    "job posting: software engineer",
    "job posting: senior developer",
    "job posting: tech lead",
    "job posting: engineering manager",
    "recently funded",
    "new CTO hired",
    "digital transformation initiative",
    "technology modernization",
    "cloud migration",
    "platform rebuild",
    "scaling engineering team",
    "offshore development",
    "nearshore development",
    "IT outsourcing",
    "staff augmentation",
]

SCRAPE_SOURCES = {
    # API-based enrichment sources (require keys in .env)
    "apollo": {
        "url": "https://api.apollo.io/v1/mixed_people/search",
        "enabled": True,
        "priority": 1,
    },
    "lusha": {
        "url": "https://api.lusha.com/prospecting/search",
        "enabled": True,
        "priority": 2,
    },
    # UAE business directories
    "dubai_chamber": {
        "url": "https://www.dubaichamber.com/business-directory/",
        "enabled": True,
        "priority": 3,
    },
    "abudhabi_chamber": {
        "url": "https://www.abudhabichamber.ae/members-directory",
        "enabled": True,
        "priority": 4,
    },
    "zawya": {
        "url": "https://www.zawya.com/en/company/search",
        "enabled": True,
        "priority": 5,
    },
    # UAE trade show exhibitors
    "gulfood": {
        "url": "https://www.gulfood.com/exhibitors",
        "enabled": True,
        "priority": 6,
    },
    "big5": {
        "url": "https://thebig5.ae/exhibitors",
        "enabled": True,
        "priority": 7,
    },
    # Social/professional (rate-limited, use as fallback)
    "linkedin": {
        "url": "https://www.linkedin.com/search/results/companies/",
        "enabled": True,
        "priority": 8,
    },
}
