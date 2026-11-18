"""
Signal Agent — searches Google News RSS for company buying signals and saves
structured results to the prospect_signals table.

Usage:
    python main.py signals --sector agri_aqua --days 30
    python main.py signals --sector fintech --days 14
"""
import re
import time
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
from xml.etree import ElementTree as ET

import httpx
from loguru import logger
from rich.console import Console
from rich.table import Table

from database.db import get_db
from database.models import Company, ProspectSignal

console = Console()

# Google News RSS endpoint — no API key required
_RSS_URL = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

# Seconds to wait between HTTP requests (avoid rate-limiting)
_REQUEST_DELAY = 1.2

# Maximum articles to evaluate per signal-type query per company
_MAX_ARTICLES = 8


# ── Signal definitions ───────────────────────────────────────────────────────
# Each entry:
#   query    : Google News search string ({name} is replaced with company name)
#   strong   : keywords worth 3 pts each (decisive evidence)
#   medium   : keywords worth 1.5 pts each (supporting evidence)
#   weak     : keywords worth 0.5 pts each (tangential evidence)
#
# Strength thresholds (raw pts → 1-5):
#   0       → skip (irrelevant)
#   0 < x < 1   → 1
#   1 ≤ x < 2.5 → 2
#   2.5 ≤ x < 4 → 3
#   4 ≤ x < 6   → 4
#   ≥ 6         → 5

SIGNAL_CONFIG: dict[str, dict] = {
    "hiring_erp_role": {
        "query": '"{name}" ERP OR "Dynamics 365" OR SAP OR Oracle hiring OR vacancy OR job',
        "strong": [
            "erp", "dynamics 365", "dynamics365", "sap", "oracle", "erp manager",
            "erp consultant", "erp implementation", "it director", "it manager",
            "erp administrator",
        ],
        "medium": [
            "software engineer", "technology manager", "digital", "system",
            "implementation", "enterprise software",
        ],
        "weak": ["hiring", "job", "vacancy", "recruit", "career", "position open"],
    },
    "expansion_news": {
        "query": '"{name}" expansion OR acquisition OR merger OR "new facility" OR "new office" OR "new market"',
        "strong": [
            "acquisition", "merger", "acquires", "acquired by", "new facility",
            "new plant", "new factory", "expands to", "entering market",
            "new office", "joint venture",
        ],
        "medium": [
            "expansion", "growth", "new market", "opens in", "launches in",
            "regional expansion", "new branch", "presence in",
        ],
        "weak": ["invest", "build", "develop", "announce", "strategic"],
    },
    "funding_round": {
        "query": '"{name}" funding OR raised OR investment OR "series a" OR "series b" OR "series c" OR capital',
        "strong": [
            "series a", "series b", "series c", "seed round", "raised $", "raised aed",
            "funding round", "investment round", "venture capital", "vc funding",
            "secured funding", "pre-series",
        ],
        "medium": [
            "funding", "investment", "capital", "investor", "raised", "backed by",
            "strategic investment",
        ],
        "weak": ["finance", "financial", "backed", "support", "grant"],
    },
    "leadership_change": {
        "query": '"{name}" CEO OR CFO OR CTO OR "IT director" OR "chief digital" appointed OR joins OR hired OR named',
        "strong": [
            "named ceo", "named cfo", "named cto", "new ceo", "new cfo", "new cto",
            "appointed ceo", "appointed cfo", "appointed cto", "it director appointed",
            "chief digital officer", "chief information officer", "new cio",
        ],
        "medium": [
            "joins as", "hired as", "promoted to", "appointed as", "new director",
            "new vp", "head of", "joins the team",
        ],
        "weak": ["leadership", "executive", "management", "officer", "board"],
    },
    "tech_stack_mention": {
        "query": '"{name}" "digital transformation" OR "ERP implementation" OR upgrade OR modernization OR cloud migration',
        "strong": [
            "digital transformation", "erp implementation", "erp upgrade", "erp rollout",
            "dynamics 365 implementation", "sap implementation", "oracle implementation",
            "cloud migration", "system modernization", "legacy replacement",
        ],
        "medium": [
            "technology upgrade", "digital initiative", "new system", "platform migration",
            "it transformation", "going digital", "tech modernization",
        ],
        "weak": ["technology", "software", "platform", "solution", "system"],
    },
    "regulatory_change": {
        "query": '"{name}" compliance OR VAT OR "e-invoicing" OR regulation OR mandatory OR "food safety"',
        "strong": [
            "e-invoicing", "vat", "compliance mandate", "regulatory requirement",
            "mandatory reporting", "food safety regulation", "haccp", "iso certification",
            "data protection law", "uae data law",
        ],
        "medium": [
            "compliance", "regulatory", "regulation", "certification", "audit",
            "reporting requirement", "standard",
        ],
        "weak": ["law", "rule", "policy", "government", "authority", "ministry"],
    },
}


class SignalAgent:
    """
    Fetches Google News RSS results for each company in a sector, classifies
    articles into 6 buying signal types, scores each 1–5, and persists them
    to prospect_signals.
    """

    def __init__(self, days: int = 30):
        self.days = days
        self.cutoff = datetime.utcnow() - timedelta(days=days)
        self._http = httpx.Client(
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
            follow_redirects=True,
            timeout=15.0,
        )

    # ── Public ───────────────────────────────────────────────────────────────

    def run(self, sector: str) -> dict:
        with get_db() as db:
            companies = (
                db.query(Company)
                .filter(Company.sector == sector)
                .order_by(Company.name)
                .all()
            )
            company_list = [(c.id, c.name) for c in companies]

        if not company_list:
            console.print(f"[yellow]No companies found for sector=[bold]{sector}[/bold][/yellow]")
            return {"companies": 0, "signals_saved": 0, "skipped": 0}

        console.print(
            f"\n[bold]Signal scan[/bold] · sector=[cyan]{sector}[/cyan] "
            f"· companies=[cyan]{len(company_list)}[/cyan] "
            f"· look-back=[cyan]{self.days}d[/cyan] (since {self.cutoff.date()})\n"
        )

        total_saved = total_skipped = 0

        for idx, (company_id, company_name) in enumerate(company_list, 1):
            console.print(
                f"  [{idx:>3}/{len(company_list)}] [bold]{company_name}[/bold]",
                end=" ",
            )
            saved, skipped = self._process_company(company_id, company_name)
            total_saved += saved
            total_skipped += skipped
            if saved:
                console.print(f"[green]+{saved} signal{'s' if saved != 1 else ''}[/green]")
            else:
                console.print("[dim]no new signals[/dim]")

        return {
            "companies": len(company_list),
            "signals_saved": total_saved,
            "skipped_duplicates": total_skipped,
        }

    # ── Private ──────────────────────────────────────────────────────────────

    def _process_company(self, company_id: int, company_name: str) -> tuple[int, int]:
        """Return (saved, skipped_duplicates) for one company across all signal types."""
        saved = skipped = 0
        seen_urls: set[str] = set()  # deduplicate within a single run

        for signal_type, config in SIGNAL_CONFIG.items():
            query = config["query"].format(name=company_name)
            articles = self._fetch_rss(query)
            time.sleep(_REQUEST_DELAY)

            for article in articles[:_MAX_ARTICLES]:
                url = article["url"]

                # Skip within-run duplicates
                if url in seen_urls:
                    continue
                seen_urls.add(url)

                # Apply date cutoff
                pub_date = article["pub_date"]
                if pub_date and pub_date < self.cutoff:
                    continue

                text = f"{article['title']} {article['description']}".lower()
                strength = self._score_strength(text, company_name, config)
                if strength == 0:
                    continue  # Article doesn't actually mention relevant signals

                excerpt = self._build_excerpt(article)

                # Persist — skip if (company_id, signal_source) already in DB
                with get_db() as db:
                    already = (
                        db.query(ProspectSignal)
                        .filter(
                            ProspectSignal.company_id == company_id,
                            ProspectSignal.signal_source == url,
                        )
                        .first()
                    )
                    if already:
                        skipped += 1
                        continue

                    db.add(ProspectSignal(
                        company_id=company_id,
                        signal_type=signal_type,
                        signal_source=url,
                        signal_date=pub_date,
                        signal_strength=strength,
                        signal_excerpt=excerpt,
                    ))

                saved += 1
                logger.debug(
                    f"[SignalAgent] Saved: company_id={company_id} "
                    f"type={signal_type} strength={strength} url={url[:80]}"
                )

        return saved, skipped

    def _fetch_rss(self, query: str) -> list[dict]:
        """Fetch and parse a Google News RSS feed. Returns [] on any error."""
        url = _RSS_URL.format(query=quote_plus(query))
        try:
            resp = self._http.get(url)
            resp.raise_for_status()
            return self._parse_rss(resp.text)
        except httpx.HTTPStatusError as exc:
            logger.debug(f"[SignalAgent] HTTP {exc.response.status_code} for query={query!r}")
        except Exception as exc:
            logger.debug(f"[SignalAgent] Fetch error for query={query!r}: {exc}")
        return []

    def _parse_rss(self, xml_text: str) -> list[dict]:
        """Parse Google News RSS XML into a list of article dicts."""
        articles = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            logger.debug(f"[SignalAgent] RSS parse error: {exc}")
            return []

        for item in root.findall(".//item"):
            title = self._text(item, "title")
            # Google News sometimes puts the real URL in <link> as a text node
            # between tags; ElementTree gives us the *tail* of the previous element.
            # The most reliable source is the <link> element itself or <guid>.
            link = self._text(item, "link") or self._text(item, "guid") or ""
            description = self._strip_html(self._text(item, "description") or "")
            pub_raw = self._text(item, "pubDate") or ""
            pub_date: datetime | None = None
            if pub_raw:
                try:
                    pub_date = parsedate_to_datetime(pub_raw).replace(tzinfo=None)
                except Exception:
                    pass

            if not link:
                continue

            articles.append({
                "title": title,
                "url": link,
                "description": description,
                "pub_date": pub_date,
            })

        return articles

    def _score_strength(self, text: str, company_name: str, config: dict) -> int:
        """
        Score 0–5 based on how many signal-specific keywords appear in the text.
        Returns 0 when the article is clearly irrelevant (zero keyword hits at any tier).
        """
        strong_hits = sum(1 for kw in config["strong"] if kw in text)
        medium_hits = sum(1 for kw in config["medium"] if kw in text)
        weak_hits   = sum(1 for kw in config["weak"]   if kw in text)

        # Require at least one weak hit — pure name matches with no signal words
        # are not useful.
        if strong_hits == 0 and medium_hits == 0 and weak_hits == 0:
            return 0

        # Company name appearing in the title is a strong relevance boost
        title_boost = 0.5 if company_name.lower() in text else 0.0

        raw = (strong_hits * 3.0) + (medium_hits * 1.5) + (weak_hits * 0.5) + title_boost

        if raw >= 6:
            return 5
        if raw >= 4:
            return 4
        if raw >= 2.5:
            return 3
        if raw >= 1:
            return 2
        return 1

    def _build_excerpt(self, article: dict) -> str:
        """Build a short human-readable excerpt from title + description."""
        title = (article.get("title") or "").strip()
        desc  = (article.get("description") or "").strip()
        parts = filter(None, [title, desc])
        return ". ".join(parts)[:500]

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _text(element: ET.Element, tag: str) -> str:
        child = element.find(tag)
        if child is None:
            return ""
        # Some feeds put content in .text, others in .tail
        return (child.text or child.tail or "").strip()

    @staticmethod
    def _strip_html(s: str) -> str:
        return re.sub(r"<[^>]+>", " ", s).strip()

    def close(self):
        self._http.close()


# ── Pretty-print summary ─────────────────────────────────────────────────────

def print_summary(sector: str, days: int, result: dict) -> None:
    table = Table(title=f"Signal Scan — {sector} ({days}d look-back)", show_header=True)
    table.add_column("Metric", style="cyan")
    table.add_column("Value", justify="right", style="bold")
    table.add_row("Companies scanned", str(result["companies"]))
    table.add_row("New signals saved", str(result["signals_saved"]))
    table.add_row("Skipped (duplicates)", str(result.get("skipped_duplicates", 0)))
    console.print()
    console.print(table)


def show_recent_signals(sector: str, limit: int = 20) -> None:
    """Print a quick table of the signals just written."""
    from sqlalchemy import desc

    with get_db() as db:
        rows = (
            db.query(ProspectSignal, Company)
            .join(Company, ProspectSignal.company_id == Company.id)
            .filter(Company.sector == sector)
            .order_by(desc(ProspectSignal.created_at))
            .limit(limit)
            .all()
        )
        # Eagerly copy all needed values into plain dicts before the session closes.
        data = [
            {
                "company_name":    company.name,
                "signal_type":     sig.signal_type,
                "signal_strength": sig.signal_strength,
                "signal_date":     sig.signal_date,
                "signal_excerpt":  sig.signal_excerpt,
            }
            for sig, company in rows
        ]

    if not data:
        return

    t = Table(title=f"Latest signals for {sector}", show_header=True)
    t.add_column("Company",        max_width=28)
    t.add_column("Type",           style="cyan",   max_width=20)
    t.add_column("Str", justify="center", style="bold")
    t.add_column("Date",           style="dim",    max_width=12)
    t.add_column("Excerpt",        max_width=55)

    strength_colors = {1: "dim", 2: "blue", 3: "yellow", 4: "orange3", 5: "bold red"}

    for row in data:
        color = strength_colors.get(row["signal_strength"], "white")
        date_str = row["signal_date"].strftime("%Y-%m-%d") if row["signal_date"] else "—"
        t.add_row(
            row["company_name"][:28],
            row["signal_type"],
            f"[{color}]{row['signal_strength']}[/{color}]",
            date_str,
            (row["signal_excerpt"] or "")[:55],
        )

    console.print(t)
