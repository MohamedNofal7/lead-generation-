import io
from datetime import datetime, timedelta

from flask import Flask, render_template, jsonify, request, redirect, url_for, flash, send_file
from sqlalchemy import func, desc, text

from config.settings import settings
from database.db import get_db_session, init_db
from database.models import ApolloCredit, Company, Contact, Lead, Signal, ScrapeRun, LeadStatus
from config.signal_playbooks import PLAYBOOKS, URGENCY_TIERS

app = Flask(__name__)
app.secret_key = settings.secret_key

# --- authentication (added by apply_auth_patch.py) ---
from flask_login import current_user
from dashboard.auth import login_manager, auth_bp

login_manager.init_app(app)
app.register_blueprint(auth_bp)



@app.before_request
def require_login():
    """Protects every route. Auth pages and static files stay public."""
    if request.endpoint in (None, "static"):
        return
    if request.endpoint.startswith("auth."):
        return
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.path))




@app.route("/")
def index():
    db = get_db_session()
    try:
        now = datetime.utcnow()
        week_ago = now - timedelta(days=7)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        total_leads = db.query(func.count(Lead.id)).scalar()
        qualified = db.query(func.count(Lead.id)).filter(Lead.status == LeadStatus.QUALIFIED).scalar()
        new_this_week = db.query(func.count(Lead.id)).filter(Lead.created_at >= week_ago).scalar()
        avg_score = db.query(func.avg(Lead.score)).filter(Lead.score.isnot(None)).scalar()

        total_companies = db.query(func.count(Company.id)).scalar()
        enriched_companies = db.query(func.count(Company.id)).filter(Company.apollo_id.isnot(None)).scalar()

        total_contacts = db.query(func.count(Contact.id)).scalar()
        contacts_with_email = db.query(func.count(Contact.id)).filter(
            Contact.email != "", Contact.email.isnot(None)
        ).scalar()

        credits_used = db.query(func.sum(ApolloCredit.credits_used)).scalar() or 0
        credits_this_month = db.query(func.sum(ApolloCredit.credits_used)).filter(
            ApolloCredit.recorded_at >= month_start
        ).scalar() or 0
        monthly_limit = settings.apollo_monthly_credit_limit

        recent_leads = (
            db.query(Lead, Company)
            .join(Company, Lead.company_id == Company.id)
            .order_by(desc(Lead.created_at))
            .limit(10)
            .all()
        )

        top_leads = (
            db.query(Lead, Company)
            .join(Company, Lead.company_id == Company.id)
            .filter(Lead.status == LeadStatus.QUALIFIED)
            .order_by(desc(Lead.score))
            .limit(10)
            .all()
        )

        by_sector = (
            db.query(Company.sector, func.count(Lead.id).label("count"))
            .join(Lead, Lead.company_id == Company.id)
            .group_by(Company.sector)
            .all()
        )

        by_status = (
            db.query(Lead.status, func.count(Lead.id).label("count"))
            .group_by(Lead.status)
            .all()
        )

        contacts_by_title = (
            db.query(Contact.title, func.count(Contact.id).label("cnt"))
            .filter(Contact.title.isnot(None), Contact.title != "")
            .group_by(Contact.title)
            .order_by(desc("cnt"))
            .limit(12)
            .all()
        )

        contacts_by_sector = (
            db.query(Company.sector, func.count(Contact.id).label("cnt"))
            .join(Contact, Contact.company_id == Company.id)
            .filter(Company.sector.isnot(None), Company.sector != "")
            .group_by(Company.sector)
            .order_by(desc("cnt"))
            .all()
        )

        last_run = db.query(ScrapeRun).order_by(desc(ScrapeRun.started_at)).first()

        linkedin_sent = db.execute(
            text("SELECT COUNT(*) FROM linkedin_outreach WHERE status = 'sent'")
        ).scalar() or 0

        status_data = {
            "labels": [str(s.value) if hasattr(s, "value") else str(s) for s, _ in by_status],
            "values": [c for _, c in by_status],
        }
        sector_data = {
            "labels": [str(s) if s else "Unknown" for s, _ in by_sector],
            "values": [c for _, c in by_sector],
        }
        title_data = {
            "labels": [t for t, _ in contacts_by_title],
            "values": [c for _, c in contacts_by_title],
        }
        contact_sector_data = {
            "labels": [str(s) for s, _ in contacts_by_sector],
            "values": [c for _, c in contacts_by_sector],
        }

        recent_contacts = (
            db.query(Contact, Company)
            .join(Company, Contact.company_id == Company.id)
            .order_by(desc(Contact.created_at))
            .limit(10)
            .all()
        )

        return render_template(
            "index.html",
            total_leads=total_leads,
            qualified=qualified,
            new_this_week=new_this_week,
            avg_score=round(avg_score or 0, 1),
            total_companies=total_companies,
            enriched_companies=enriched_companies,
            total_contacts=total_contacts,
            contacts_with_email=contacts_with_email,
            credits_used=credits_used,
            credits_this_month=credits_this_month,
            monthly_limit=monthly_limit,
            recent_leads=recent_leads,
            top_leads=top_leads,
            by_sector=by_sector,
            last_run=last_run,
            status_data=status_data,
            sector_data=sector_data,
            title_data=title_data,
            contact_sector_data=contact_sector_data,
            recent_contacts=recent_contacts,
            linkedin_sent=linkedin_sent,
        )
    finally:
        db.close()


@app.route("/leads")
def leads():
    db = get_db_session()
    try:
        status_filter = request.args.get("status", "")
        sector_filter = request.args.get("sector", "")
        page = int(request.args.get("page", 1))
        per_page = 25

        q = db.query(Lead, Company).join(Company, Lead.company_id == Company.id)
        if status_filter:
            q = q.filter(Lead.status == status_filter)
        if sector_filter:
            q = q.filter(Lead.sector == sector_filter)

        total = q.count()
        leads_list = q.order_by(desc(Lead.score), desc(Lead.created_at)).offset((page - 1) * per_page).limit(per_page).all()
        sectors = [r[0] for r in db.query(Lead.sector).distinct().all() if r[0]]
        statuses = [s.value for s in LeadStatus]

        return render_template(
            "leads.html",
            leads=leads_list,
            total=total,
            page=page,
            per_page=per_page,
            status_filter=status_filter,
            sector_filter=sector_filter,
            sectors=sectors,
            statuses=statuses,
        )
    finally:
        db.close()


@app.route("/leads/<int:lead_id>")
def lead_detail(lead_id: int):
    db = get_db_session()
    try:
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        if not lead:
            flash("Lead not found", "error")
            return redirect(url_for("leads"))
        company = db.query(Company).filter(Company.id == lead.company_id).first()
        contact = db.query(Contact).filter(Contact.id == lead.contact_id).first() if lead.contact_id else None
        signals = db.query(Signal).filter(Signal.company_id == company.id).all() if company else []
        all_contacts = db.query(Contact).filter(Contact.company_id == company.id).all() if company else []
        return render_template(
            "lead_detail.html",
            lead=lead,
            company=company,
            contact=contact,
            signals=signals,
            all_contacts=all_contacts,
        )
    finally:
        db.close()


@app.route("/contacts")
def contacts():
    db = get_db_session()
    try:
        sector_filter = request.args.get("sector", "")
        search = request.args.get("q", "").strip()
        page = int(request.args.get("page", 1))
        per_page = 50

        q = db.query(Contact, Company).join(Company, Contact.company_id == Company.id)
        if sector_filter:
            q = q.filter(Company.sector == sector_filter)
        if search:
            q = q.filter(
                Contact.full_name.ilike(f"%{search}%") |
                Contact.title.ilike(f"%{search}%") |
                Company.name.ilike(f"%{search}%")
            )

        total = q.count()
        rows = (
            q.order_by(Company.name, Contact.full_name)
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )
        sectors = [r[0] for r in db.query(Company.sector).distinct().all() if r[0]]

        contacts_with_email = db.query(func.count(Contact.id)).filter(
            Contact.email.isnot(None), Contact.email != ""
        ).scalar()
        companies_covered = db.query(func.count(func.distinct(Contact.company_id))).scalar()

        return render_template(
            "contacts.html",
            rows=rows,
            total=total,
            page=page,
            per_page=per_page,
            sector_filter=sector_filter,
            search=search,
            sectors=sectors,
            contacts_with_email=contacts_with_email,
            companies_covered=companies_covered,
        )
    finally:
        db.close()


@app.route("/pipeline")
def pipeline():
    db = get_db_session()
    try:
        runs = db.query(ScrapeRun).order_by(desc(ScrapeRun.started_at)).limit(25).all()
        total_runs = db.query(func.count(ScrapeRun.id)).scalar()
        total_leads_found = db.query(func.sum(ScrapeRun.leads_found)).scalar() or 0
        total_enriched_runs = db.query(func.sum(ScrapeRun.leads_enriched)).scalar() or 0
        total_qualified_runs = db.query(func.sum(ScrapeRun.leads_qualified)).scalar() or 0
        last_run = db.query(ScrapeRun).order_by(desc(ScrapeRun.started_at)).first()
        return render_template(
            "pipeline.html",
            runs=runs,
            total_runs=total_runs,
            total_leads_found=total_leads_found,
            total_enriched_runs=total_enriched_runs,
            total_qualified_runs=total_qualified_runs,
            last_run=last_run,
        )
    finally:
        db.close()


@app.route("/linkedin")
def linkedin_page():
    db = get_db_session()
    try:
        status_filter = request.args.get("status", "all")
        params = {}
        sql = """
            SELECT lo.*, c.full_name, c.title, co.name AS company_name, co.sector
            FROM linkedin_outreach lo
            LEFT JOIN contacts c ON c.id = lo.contact_id
            LEFT JOIN companies co ON co.id = lo.company_id
        """
        if status_filter == "active":
            sql += " WHERE lo.status IN ('queued', 'sent', 'accepted')"
        elif status_filter != "all":
            sql += " WHERE lo.status = :status"
            params["status"] = status_filter
        sql += " ORDER BY lo.id ASC"
        rows = db.execute(text(sql), params).mappings().all()

        # Count rows per status for the filter pills
        status_counts = {row["status"]: row["count"] for row in db.execute(
            text("SELECT status, COUNT(*) AS count FROM linkedin_outreach GROUP BY status")
        ).mappings().all()}

        return render_template(
            "linkedin.html",
            rows=rows,
            status_counts=status_counts,
            status_filter=status_filter,
        )
    finally:
        db.close()


@app.route("/leads/<int:lead_id>/update_status", methods=["POST"])
def update_lead_status(lead_id: int):
    new_status = request.form.get("status")
    db = get_db_session()
    try:
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        if lead and new_status in [s.value for s in LeadStatus]:
            lead.status = new_status
            db.commit()
            flash("Status updated successfully.", "success")
    finally:
        db.close()
    return redirect(url_for("lead_detail", lead_id=lead_id))


@app.route("/opportunities")
def opportunities():
    db = get_db_session()
    try:
        page = int(request.args.get("page", 1))
        per_page = 50

        q = (
            db.query(Lead, Company, Contact)
            .join(Company, Lead.company_id == Company.id)
            .outerjoin(Contact, Lead.contact_id == Contact.id)
            .filter(Lead.status == LeadStatus.CONVERTED)
            .order_by(desc(Lead.updated_at))
        )
        total = q.count()
        results = q.offset((page - 1) * per_page).limit(per_page).all()

        rows = [
            {
                "id": lead.id,
                "company_name": company.name if company else None,
                "industry": company.industry if company else None,
                "sector": lead.sector,
                "full_name": contact.full_name if contact else None,
                "title": contact.title if contact else None,
                "email": contact.email if contact else None,
                "linkedin_url": contact.linkedin_url if contact else None,
                "score": lead.score,
                "assigned_to": lead.assigned_to,
                "notes": lead.notes,
                "created_at": lead.created_at,
                "updated_at": lead.updated_at,
            }
            for lead, company, contact in results
        ]

        return render_template(
            "opportunities.html",
            rows=rows,
            total=total,
            page=page,
            per_page=per_page,
        )
    finally:
        db.close()


@app.route("/pipeline/run", methods=["POST"])
def trigger_pipeline():
    import threading
    from scheduler.pipeline_scheduler import run_full_pipeline
    threading.Thread(target=run_full_pipeline, daemon=True).start()
    flash("Full pipeline started in background.", "success")
    return redirect(url_for("pipeline"))


@app.route("/pipeline/scrape", methods=["POST"])
def trigger_scrape():
    import threading
    from scheduler.pipeline_scheduler import run_scrape_pipeline
    threading.Thread(target=run_scrape_pipeline, daemon=True).start()
    flash("Scrape job started in background.", "success")
    return redirect(url_for("pipeline"))


@app.route("/export/leads")
def export_leads():
    try:
        import pandas as pd
    except ImportError:
        flash("Export requires pandas and openpyxl. Run: pip install pandas openpyxl", "error")
        return redirect(url_for("leads"))

    db = get_db_session()
    try:
        rows = (
            db.query(Lead, Company)
            .join(Company, Lead.company_id == Company.id)
            .order_by(desc(Lead.score), desc(Lead.created_at))
            .all()
        )
        data = [
            {
                "Company": company.name,
                "Industry": company.industry or "",
                "Sector": lead.sector or "",
                "Country": company.country or "",
                "City": company.city or "",
                "Employees": company.employee_count or "",
                "Employee Range": company.employee_range or "",
                "Funding Stage": company.funding_stage or "",
                "Website": company.website or "",
                "LinkedIn": company.linkedin_url or "",
                "Lead Source": lead.source or "",
                "Lead Score": lead.score or 0,
                "Lead Status": lead.status.value,
                "Created Date": lead.created_at.strftime("%Y-%m-%d"),
            }
            for lead, company in rows
        ]
    finally:
        db.close()

    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Leads")
        ws = writer.sheets["Leads"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(
                len(str(col[0].value or "")), max((len(str(c.value or "")) for c in col), default=0)
            ) + 4
    output.seek(0)
    filename = f"pioneers_leads_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )


@app.route("/export/contacts")
def export_contacts():
    try:
        import pandas as pd
    except ImportError:
        flash("Export requires pandas and openpyxl. Run: pip install pandas openpyxl", "error")
        return redirect(url_for("contacts"))

    db = get_db_session()
    try:
        rows = (
            db.query(Contact, Company)
            .join(Company, Contact.company_id == Company.id)
            .order_by(Company.name, Contact.full_name)
            .all()
        )
        data = [
            {
                "Full Name": contact.full_name or "",
                "Title": contact.title or "",
                "Department": contact.department or "",
                "Seniority": contact.seniority or "",
                "Decision Maker": "Yes" if contact.is_decision_maker else "No",
                "Email": contact.email or "",
                "Email Verified": "Yes" if contact.email_verified else "No",
                "Phone": contact.phone or "",
                "LinkedIn": contact.linkedin_url or "",
                "Company": company.name,
                "Sector": company.sector or "",
                "Country": company.country or "",
                "City": company.city or "",
                "Company Website": company.website or "",
            }
            for contact, company in rows
        ]
    finally:
        db.close()

    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Contacts")
        ws = writer.sheets["Contacts"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(
                len(str(col[0].value or "")), max((len(str(c.value or "")) for c in col), default=0)
            ) + 4
    output.seek(0)
    filename = f"pioneers_contacts_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )


@app.route("/signals")
def signals_dashboard():
    db = get_db_session()
    try:
        # Aggregate signals with company info, ordered by strongest decayed score
        rows = (
            db.query(Signal, Company)
            .join(Company, Signal.company_id == Company.id)
            .filter(Signal.playbook_key.isnot(None))
            .order_by(desc(Signal.decayed_score), desc(Signal.detected_at))
            .limit(200)
            .all()
        )

        # Counts by urgency tier (from leads)
        tier_counts = {tier: 0 for tier in URGENCY_TIERS}
        for tier_row in db.query(Lead.urgency_tier, func.count(Lead.id)).group_by(Lead.urgency_tier).all():
            if tier_row[0] in tier_counts:
                tier_counts[tier_row[0]] = tier_row[1]

        # Counts by signal category
        category_counts = {}
        for cat_row in db.query(Signal.signal_category, func.count(Signal.id)).group_by(Signal.signal_category).all():
            if cat_row[0]:
                category_counts[cat_row[0]] = cat_row[1]

        # HOT leads (for the hot panel)
        hot_leads = (
            db.query(Lead, Company)
            .join(Company, Lead.company_id == Company.id)
            .filter(Lead.urgency_tier == "HOT")
            .order_by(desc(Lead.signal_stack_score))
            .limit(20)
            .all()
        )

        total_signals = db.query(func.count(Signal.id)).scalar()
        active_signals = db.query(func.count(Signal.id)).filter(
            Signal.expires_at > datetime.utcnow()
        ).scalar()

        return render_template(
            "signals.html",
            rows=rows,
            hot_leads=hot_leads,
            tier_counts=tier_counts,
            category_counts=category_counts,
            urgency_tiers=URGENCY_TIERS,
            playbooks=PLAYBOOKS,
            total_signals=total_signals,
            active_signals=active_signals,
            now=datetime.utcnow(),
        )
    finally:
        db.close()


@app.route("/outreach")
def outreach():
    db = get_db_session()
    try:
        status_filter = request.args.get("status", "all")
        page = int(request.args.get("page", 1))
        per_page = 50

        if status_filter == "uncontacted":
            # Contacts with no outreach_log row at all — never emailed.
            sql = """
                SELECT
                    NULL            AS id,
                    ct.id           AS contact_id,
                    co.name         AS company_name,
                    ct.full_name,
                    ct.title,
                    NULL            AS channel,
                    NULL            AS angle,
                    NULL            AS status,
                    NULL            AS touches,
                    NULL            AS contacted_on,
                    NULL            AS last_touch_on,
                    NULL            AS followup_due,
                    0               AS replied,
                    NULL            AS reply_notes,
                    NULL            AS notes
                FROM contacts ct
                LEFT JOIN outreach_log ol ON ol.contact_id = ct.id
                LEFT JOIN companies co ON co.id = ct.company_id
                WHERE ol.id IS NULL
                ORDER BY co.name, ct.full_name
            """
            all_rows = db.execute(text(sql)).mappings().all()
        else:
            where = ""
            params = {}
            if status_filter not in ("all", ""):
                where = "WHERE ol.status = :status"
                params["status"] = status_filter

            sql = f"""
                SELECT
                    ol.id,
                    ct.id           AS contact_id,
                    co.name        AS company_name,
                    ct.full_name,
                    ct.title,
                    ol.channel,
                    ol.angle,
                    ol.status,
                    ol.touches,
                    ol.contacted_on,
                    ol.last_touch_on,
                    ol.followup_due,
                    ol.replied,
                    ol.reply_notes,
                    ol.notes
                FROM outreach_log ol
                LEFT JOIN contacts ct ON ct.id = ol.contact_id
                LEFT JOIN companies co ON co.id = ol.company_id
                {where}
                ORDER BY
                    CASE WHEN ol.followup_due IS NULL THEN 1 ELSE 0 END,
                    ol.followup_due ASC,
                    ol.status
            """
            all_rows = db.execute(text(sql), params).mappings().all()

        total = len(all_rows)
        rows = all_rows[(page - 1) * per_page : page * per_page]

        status_counts = {
            row["status"]: row["count"]
            for row in db.execute(
                text("SELECT status, COUNT(*) AS count FROM outreach_log GROUP BY status")
            ).mappings().all()
        }

        uncontacted_count = db.execute(text("""
            SELECT COUNT(*)
            FROM contacts ct
            LEFT JOIN outreach_log ol ON ol.contact_id = ct.id
            WHERE ol.id IS NULL
        """)).scalar() or 0

        kpi = {
            "total": db.execute(text("SELECT COUNT(*) FROM outreach_log")).scalar() or 0,
            "followup_sent": status_counts.get("followup_sent", 0),
            "contacted": status_counts.get("contacted", 0),
            "replied": status_counts.get("replied", 0),
            "uncontacted": uncontacted_count,
        }

        needs_action = db.execute(text("""
            SELECT
                co.name    AS company_name,
                ct.full_name,
                ct.title,
                ol.followup_due,
                CAST(julianday('now') - julianday(ol.followup_due) AS INTEGER) AS days_overdue
            FROM outreach_log ol
            LEFT JOIN contacts ct ON ct.id = ol.contact_id
            LEFT JOIN companies co ON co.id = ol.company_id
            WHERE ol.followup_due <= date('now')
              AND ol.status NOT IN ('replied', 'skip', 'disqualified')
            ORDER BY ol.followup_due ASC
        """)).mappings().all()

        return render_template(
            "outreach.html",
            rows=rows,
            total=total,
            page=page,
            per_page=per_page,
            status_filter=status_filter,
            status_counts=status_counts,
            kpi=kpi,
            needs_action=needs_action,
        )
    finally:
        db.close()


def _convert_lead_to_opportunity(db, contact_id, company_id, channel):
    """A contact replied (email or LinkedIn) — promote their lead to CONVERTED
    (opportunity stage) so it surfaces in the pipeline. Creates a lead if one
    doesn't already exist for this contact/company, since most outreach
    contacts aren't linked back to a leads row today."""
    lead_id = None
    if contact_id:
        lead_id = db.execute(
            text("SELECT id FROM leads WHERE contact_id = :cid LIMIT 1"),
            {"cid": contact_id},
        ).scalar()
    if not lead_id and company_id:
        lead_id = db.execute(
            text("SELECT id FROM leads WHERE company_id = :coid LIMIT 1"),
            {"coid": company_id},
        ).scalar()

    now_dt = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.utcnow().date().isoformat()
    event_note = f"Converted to opportunity: contact replied via {channel} on {today}."

    if lead_id:
        existing = db.execute(
            text("SELECT contact_id, notes FROM leads WHERE id = :lid"),
            {"lid": lead_id},
        ).mappings().first()

        set_parts = ["status = :status", "updated_at = :now"]
        params = {"status": LeadStatus.CONVERTED.value, "now": now_dt, "lid": lead_id}

        # Backfill contact_id if this lead wasn't linked to a person yet.
        if existing and not existing["contact_id"] and contact_id:
            set_parts.append("contact_id = :cid")
            params["cid"] = contact_id

        merged_notes = (
            f"{existing['notes']}\n{event_note}" if existing and existing["notes"] else event_note
        )
        set_parts.append("notes = :notes")
        params["notes"] = merged_notes

        db.execute(
            text(f"UPDATE leads SET {', '.join(set_parts)} WHERE id = :lid"),
            params,
        )
    elif company_id:
        db.execute(
            text("""
                INSERT INTO leads (company_id, contact_id, status, source, notes, created_at, updated_at)
                VALUES (:company_id, :contact_id, :status, :source, :notes, :now, :now)
            """),
            {
                "company_id": company_id,
                "contact_id": contact_id,
                "status": LeadStatus.CONVERTED.value,
                "source": "reply_conversion",
                "notes": event_note,
                "now": now_dt,
            },
        )


@app.route("/outreach/update", methods=["POST"])
def outreach_update():
    row_id = request.form.get("row_id", type=int)
    if not row_id:
        flash("Invalid request.", "error")
        return redirect(url_for("outreach"))

    db = get_db_session()
    try:
        # Add updated_at column if this is the first update
        try:
            db.execute(text("ALTER TABLE outreach_log ADD COLUMN updated_at DATETIME"))
            db.commit()
        except Exception:
            pass

        today = datetime.utcnow().date().isoformat()
        now_dt = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        updates = {"last_touch_on": today, "updated_at": now_dt}
        is_reply = request.form.get("replied") == "1"

        if is_reply:
            updates["replied"] = 1
            updates["replied_on"] = today
            updates["status"] = "replied"
            notes = request.form.get("reply_notes", "").strip()
            if notes:
                updates["reply_notes"] = notes
        else:
            if "status" in request.form and request.form["status"]:
                updates["status"] = request.form["status"]
            if request.form.get("followup_due"):
                updates["followup_due"] = request.form["followup_due"]

        set_clause = ", ".join(f"{k} = :{k}" for k in updates)
        updates["row_id"] = row_id
        db.execute(
            text(f"UPDATE outreach_log SET {set_clause} WHERE id = :row_id"),
            updates,
        )

        if is_reply:
            row_info = db.execute(
                text("SELECT contact_id, company_id FROM outreach_log WHERE id = :row_id"),
                {"row_id": row_id},
            ).mappings().first()
            if row_info:
                _convert_lead_to_opportunity(db, row_info["contact_id"], row_info["company_id"], "email")
            flash("Updated — reply logged, lead moved to Opportunity.", "success")
        else:
            flash("Updated.", "success")

        db.commit()
    finally:
        db.close()

    next_url = request.form.get("next") or url_for("outreach")
    return redirect(next_url)


@app.route("/outreach/log", methods=["POST"])
def outreach_log_new():
    """Create the first outreach_log row for a contact who was previously uncontacted."""
    contact_id = request.form.get("contact_id", type=int)
    if not contact_id:
        flash("Invalid request.", "error")
        return redirect(url_for("outreach"))

    db = get_db_session()
    try:
        contact = db.execute(
            text("SELECT company_id FROM contacts WHERE id = :cid"),
            {"cid": contact_id},
        ).mappings().first()
        company_id = contact["company_id"] if contact else None

        today = datetime.utcnow().date().isoformat()
        db.execute(
            text("""
                INSERT INTO outreach_log
                    (contact_id, company_id, channel, status, contacted_on, last_touch_on, touches, created_at)
                VALUES
                    (:contact_id, :company_id, 'email', 'contacted', :today, :today, 1, CURRENT_TIMESTAMP)
            """),
            {"contact_id": contact_id, "company_id": company_id, "today": today},
        )
        db.commit()
        flash("Marked as contacted.", "success")
    finally:
        db.close()

    next_url = request.form.get("next") or url_for("outreach")
    return redirect(next_url)


@app.route("/api/stats")
def api_stats():
    db = get_db_session()
    try:
        by_status = db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()
        by_sector = db.query(Lead.sector, func.count(Lead.id)).group_by(Lead.sector).all()
        return jsonify({
            "by_status": {str(s): c for s, c in by_status},
            "by_sector": {str(s): c for s, c in by_sector},
            "total": db.query(func.count(Lead.id)).scalar(),
        })
    finally:
        db.close()


@app.route("/api/leads/<int:lead_id>/brief")
def api_lead_brief(lead_id: int):
    from agents.research_agent import ResearchAgent
    agent = ResearchAgent()
    brief = agent.research_single(lead_id)
    return jsonify({"brief": brief})


@app.route("/api/leads/<int:lead_id>/email")
def api_outreach_email(lead_id: int):
    from agents.research_agent import ResearchAgent
    agent = ResearchAgent()
    email = agent.generate_outreach_email(lead_id)
    return jsonify({"email": email})


def create_app():
    init_db()
    return app


if __name__ == "__main__":
    create_app().run(
        host=settings.dashboard_host,
        port=settings.dashboard_port,
        debug=settings.dashboard_debug,
    )
