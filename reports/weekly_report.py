"""
Weekly lead generation report: HTML summary + optional email delivery.
"""
import smtplib
import ssl
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from jinja2 import Template
from loguru import logger
from sqlalchemy import func

from config.settings import settings
from database.db import get_db
from database.models import Company, Contact, Lead, ScrapeRun, LeadStatus

REPORT_DIR = Path(__file__).resolve().parent.parent / "data" / "reports"

HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body { font-family: Arial, sans-serif; color: #333; max-width: 900px; margin: 0 auto; padding: 20px; }
  h1 { color: #1a4b8c; border-bottom: 2px solid #1a4b8c; }
  h2 { color: #2d6cc0; margin-top: 30px; }
  .stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin: 20px 0; }
  .stat-card { background: #f0f5ff; border-radius: 8px; padding: 15px; text-align: center; }
  .stat-value { font-size: 2em; font-weight: bold; color: #1a4b8c; }
  .stat-label { font-size: 0.85em; color: #666; }
  table { width: 100%; border-collapse: collapse; margin: 15px 0; }
  th { background: #1a4b8c; color: white; padding: 10px; text-align: left; }
  td { padding: 8px 10px; border-bottom: 1px solid #ddd; }
  tr:hover { background: #f5f8ff; }
  .badge { padding: 2px 8px; border-radius: 10px; font-size: 0.8em; }
  .qualified { background: #d4edda; color: #155724; }
  .enriched { background: #cce5ff; color: #004085; }
  .new { background: #fff3cd; color: #856404; }
  .score-high { color: #28a745; font-weight: bold; }
  .score-mid { color: #ffc107; }
  .score-low { color: #dc3545; }
  .footer { margin-top: 40px; padding-top: 15px; border-top: 1px solid #ddd; color: #888; font-size: 0.85em; }
</style>
</head>
<body>
<h1>🎯 Pioneers IT — Lead Generation Report</h1>
<p><strong>Period:</strong> {{ period_start }} to {{ period_end }}</p>

<h2>Pipeline Summary</h2>
<div class="stat-grid">
  <div class="stat-card">
    <div class="stat-value">{{ stats.total_scraped }}</div>
    <div class="stat-label">Total Scraped</div>
  </div>
  <div class="stat-card">
    <div class="stat-value">{{ stats.total_enriched }}</div>
    <div class="stat-label">Enriched</div>
  </div>
  <div class="stat-card">
    <div class="stat-value">{{ stats.total_qualified }}</div>
    <div class="stat-label">Qualified</div>
  </div>
  <div class="stat-card">
    <div class="stat-value">{{ stats.avg_score }}</div>
    <div class="stat-label">Avg Score</div>
  </div>
</div>

<h2>Top Qualified Leads</h2>
<table>
  <tr><th>Company</th><th>Sector</th><th>Employees</th><th>Score</th><th>Status</th><th>Signal</th></tr>
  {% for lead in top_leads %}
  <tr>
    <td><strong>{{ lead.company_name }}</strong><br><small>{{ lead.location }}</small></td>
    <td>{{ lead.sector }}</td>
    <td>{{ lead.employees }}</td>
    <td class="{{ 'score-high' if lead.score >= 70 else ('score-mid' if lead.score >= 40 else 'score-low') }}">{{ lead.score }}</td>
    <td><span class="badge {{ lead.status }}">{{ lead.status }}</span></td>
    <td><small>{{ lead.top_signal }}</small></td>
  </tr>
  {% endfor %}
</table>

<h2>Leads by Sector</h2>
<table>
  <tr><th>Sector</th><th>Total</th><th>Qualified</th><th>Avg Score</th></tr>
  {% for row in by_sector %}
  <tr>
    <td>{{ row.sector }}</td>
    <td>{{ row.total }}</td>
    <td>{{ row.qualified }}</td>
    <td>{{ row.avg_score }}</td>
  </tr>
  {% endfor %}
</table>

<div class="footer">
  Generated {{ generated_at }} by Pioneers IT Lead Gen Pipeline • pioneers-leadgen v1.0
</div>
</body>
</html>
"""


class WeeklyReportGenerator:
    def generate(self, days: int = 7) -> Path:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        now = datetime.utcnow()
        start = now - timedelta(days=days)

        data = self._collect_data(start, now)
        html = Template(HTML_TEMPLATE).render(**data)

        fname = REPORT_DIR / f"report_{now.strftime('%Y-%m-%d')}.html"
        fname.write_text(html, encoding="utf-8")
        logger.info(f"Report saved: {fname}")
        return fname

    def _collect_data(self, start: datetime, end: datetime) -> dict:
        with get_db() as db:
            period_leads = db.query(Lead).filter(Lead.created_at >= start).all()
            lead_ids = [l.id for l in period_leads]

            total_scraped = len(period_leads)
            total_enriched = sum(1 for l in period_leads if l.status != LeadStatus.NEW)
            total_qualified = sum(1 for l in period_leads if l.status == LeadStatus.QUALIFIED)
            scores = [l.score for l in period_leads if l.score]
            avg_score = round(sum(scores) / len(scores), 1) if scores else 0

            top_leads_raw = sorted(
                [l for l in period_leads if l.status == LeadStatus.QUALIFIED],
                key=lambda x: x.score or 0,
                reverse=True,
            )[:20]

            top_leads = []
            for l in top_leads_raw:
                co = db.query(Company).filter(Company.id == l.company_id).first()
                top_leads.append({
                    "company_name": co.name if co else "Unknown",
                    "sector": l.sector or "",
                    "location": (co.city or "") + (f", {co.country}" if co and co.country else "") if co else "",
                    "employees": co.employee_count or "" if co else "",
                    "score": l.score or 0,
                    "status": l.status.value,
                    "top_signal": l.qualification_reason[:60] + "..." if l.qualification_reason and len(l.qualification_reason) > 60 else (l.qualification_reason or ""),
                })

            sector_map: dict = {}
            for l in period_leads:
                s = l.sector or "unknown"
                if s not in sector_map:
                    sector_map[s] = {"total": 0, "qualified": 0, "scores": []}
                sector_map[s]["total"] += 1
                if l.status == LeadStatus.QUALIFIED:
                    sector_map[s]["qualified"] += 1
                if l.score:
                    sector_map[s]["scores"].append(l.score)

            by_sector = [
                {
                    "sector": s,
                    "total": v["total"],
                    "qualified": v["qualified"],
                    "avg_score": round(sum(v["scores"]) / len(v["scores"]), 1) if v["scores"] else 0,
                }
                for s, v in sorted(sector_map.items(), key=lambda x: -x[1]["qualified"])
            ]

        return {
            "period_start": start.strftime("%Y-%m-%d"),
            "period_end": end.strftime("%Y-%m-%d"),
            "generated_at": end.strftime("%Y-%m-%d %H:%M UTC"),
            "stats": {
                "total_scraped": total_scraped,
                "total_enriched": total_enriched,
                "total_qualified": total_qualified,
                "avg_score": avg_score,
            },
            "top_leads": top_leads,
            "by_sector": by_sector,
        }

    def send_by_email(self, report_path: Path):
        if not settings.smtp_user or not settings.report_recipients_list:
            logger.info("Email not configured, skipping send.")
            return

        html_content = report_path.read_text(encoding="utf-8")
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"Pioneers IT — Weekly Lead Report {datetime.utcnow().strftime('%Y-%m-%d')}"
        msg["From"] = settings.smtp_user
        msg["To"] = ", ".join(settings.report_recipients_list)
        msg.attach(MIMEText(html_content, "html"))

        context = ssl.create_default_context()
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
                server.starttls(context=context)
                server.login(settings.smtp_user, settings.smtp_password)
                server.sendmail(settings.smtp_user, settings.report_recipients_list, msg.as_string())
            logger.info(f"Report emailed to {settings.report_recipients_list}")
        except Exception as exc:
            logger.error(f"Email send failed: {exc}")
