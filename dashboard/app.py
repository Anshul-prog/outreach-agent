"""
Outreach Agent Dashboard — FastAPI + Jinja2
Reads live data from Google Sheets and serves an analytics dashboard.
"""

import sys
import os

# Add project root to path so we can import connectors/config
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Request, Query
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from connectors.sheets import get_sheet
from config import CAMPAIGN, GMAIL_ACCOUNTS, EMAILS_PER_ACCOUNT_PER_DAY
from datetime import datetime, timedelta
from collections import Counter
import math

app = FastAPI(title="Outreach Agent Dashboard")

templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(__file__), "templates")
)


# ── Helpers ──────────────────────────────────────────────────────

def _get_all_leads():
    """Fetch all leads from Google Sheets. Returns (headers, rows)."""
    try:
        sheet = get_sheet("Leads")
        all_data = sheet.get_all_values()
        if len(all_data) <= 1:
            return all_data[0] if all_data else [], []
        return all_data[0], all_data[1:]
    except Exception as e:
        print(f"Sheet error: {e}")
        return [], []


def _safe(row, idx, default=""):
    """Safely get a value from a row by index."""
    return row[idx] if idx >= 0 and len(row) > idx else default


def _col_map(headers):
    """Build a column-name → index mapping."""
    return {h: i for i, h in enumerate(headers)}


# ── Routes ───────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Serve the main dashboard page."""
    return templates.TemplateResponse("index.html", {
        "request": request,
        "campaign_goal": CAMPAIGN["goal"],
        "sender_name": CAMPAIGN.get("sender_name", "Agent"),
    })


@app.get("/api/stats")
async def get_stats():
    """Return campaign statistics as JSON."""
    headers, rows = _get_all_leads()
    if not headers:
        return {
            "total_leads": 0, "emails_found": 0, "emails_sent_total": 0,
            "emails_sent_today": 0, "replies_received": 0, "reply_rate": 0,
            "remaining_leads": 0, "total_capacity": 0, "active_accounts": 0,
            "per_account_today": {}, "campaign_goal": CAMPAIGN["goal"],
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }

    c = _col_map(headers)
    today_str = datetime.now().strftime("%Y-%m-%d")

    email_idx = c.get("Email", -1)
    sent_idx = c.get("Email Sent", -1)
    sent_date_idx = c.get("Email Sent Date", -1)
    reply_idx = c.get("Reply Received", -1)
    sent_from_idx = c.get("Sent From", -1)

    total = len(rows)
    with_email = sum(1 for r in rows if _safe(r, email_idx))
    sent_total = sum(1 for r in rows if _safe(r, sent_idx) == "Yes")
    replied = sum(1 for r in rows if _safe(r, reply_idx) == "Yes")

    # Sent today — per account
    sent_today = 0
    per_account_today = {}
    for r in rows:
        d = _safe(r, sent_date_idx)
        if d.startswith(today_str):
            sent_today += 1
            acct = _safe(r, sent_from_idx) or "unknown"
            per_account_today[acct] = per_account_today.get(acct, 0) + 1

    remaining = sum(
        1 for r in rows
        if _safe(r, email_idx) and _safe(r, sent_idx) != "Yes"
    )

    active = len(GMAIL_ACCOUNTS)
    capacity = active * EMAILS_PER_ACCOUNT_PER_DAY
    reply_rate = round(replied / sent_total * 100, 1) if sent_total > 0 else 0

    return {
        "total_leads": total,
        "emails_found": with_email,
        "emails_sent_total": sent_total,
        "emails_sent_today": sent_today,
        "replies_received": replied,
        "reply_rate": reply_rate,
        "remaining_leads": remaining,
        "total_capacity": capacity,
        "active_accounts": active,
        "per_account_today": per_account_today,
        "campaign_goal": CAMPAIGN["goal"],
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }


@app.get("/api/charts")
async def get_chart_data():
    """Return data for all four dashboard charts."""
    headers, rows = _get_all_leads()
    if not headers:
        return {
            "daily_sends": {"labels": [], "data": []},
            "status_breakdown": {"labels": [], "data": []},
            "by_location": {"labels": [], "data": []},
            "by_niche": {"labels": [], "data": []},
        }

    c = _col_map(headers)
    sent_date_idx = c.get("Email Sent Date", -1)
    status_idx = c.get("Status", -1)
    location_idx = c.get("Location", -1)
    niche_idx = c.get("Niche", -1)

    # ── 1. Daily sends (last 7 days) ──
    today = datetime.now().date()
    daily = Counter()
    for r in rows:
        d = _safe(r, sent_date_idx)
        if d:
            try:
                dt = datetime.strptime(d[:10], "%Y-%m-%d").date()
                if (today - dt).days < 7:
                    daily[d[:10]] += 1
            except ValueError:
                pass

    last_7 = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    daily_sends = {"labels": last_7, "data": [daily.get(d, 0) for d in last_7]}

    # ── 2. Status breakdown ──
    statuses = Counter()
    for r in rows:
        s = _safe(r, status_idx) or "New"
        statuses[s] += 1
    status_breakdown = {"labels": list(statuses.keys()), "data": list(statuses.values())}

    # ── 3. By location (top 10) ──
    locations = Counter()
    for r in rows:
        loc = _safe(r, location_idx)
        if loc:
            locations[loc] += 1
    top_loc = locations.most_common(10)
    by_location = {"labels": [x[0] for x in top_loc], "data": [x[1] for x in top_loc]}

    # ── 4. By niche (top 10) ──
    niches = Counter()
    for r in rows:
        n = _safe(r, niche_idx)
        if n:
            niches[n] += 1
    top_n = niches.most_common(10)
    by_niche = {"labels": [x[0] for x in top_n], "data": [x[1] for x in top_n]}

    return {
        "daily_sends": daily_sends,
        "status_breakdown": status_breakdown,
        "by_location": by_location,
        "by_niche": by_niche,
    }


@app.get("/api/leads")
async def get_leads(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    search: str = Query(""),
    status: str = Query(""),
    niche: str = Query(""),
    location: str = Query(""),
):
    """Return paginated, filterable leads."""
    headers, rows = _get_all_leads()
    if not headers:
        return {
            "leads": [], "total": 0, "page": 1,
            "per_page": per_page, "total_pages": 0,
            "filters": {"statuses": [], "niches": [], "locations": []},
        }

    c = _col_map(headers)

    # Build lead dicts
    leads = []
    for row_idx, r in enumerate(rows, start=2):
        lead = {
            "row_num": row_idx,
            "business_name": _safe(r, c.get("Business Name", 0)),
            "niche": _safe(r, c.get("Niche", 1)),
            "location": _safe(r, c.get("Location", 2)),
            "email": _safe(r, c.get("Email", 6)),
            "status": _safe(r, c.get("Status", 15)) or "New",
            "email_sent": _safe(r, c.get("Email Sent", 10)),
            "reply_received": _safe(r, c.get("Reply Received", 12)),
            "sent_date": _safe(r, c.get("Email Sent Date", 11)),
            "sent_from": _safe(r, c.get("Sent From", -1)),
        }
        leads.append(lead)

    # Collect unique filter values from ALL leads before filtering
    all_statuses = sorted(set(l["status"] for l in leads if l["status"]))
    all_niches = sorted(set(l["niche"] for l in leads if l["niche"]))
    all_locations = sorted(set(l["location"] for l in leads if l["location"]))

    # Apply filters
    if search:
        s = search.lower()
        leads = [l for l in leads if
                 s in l["business_name"].lower() or
                 s in l["email"].lower() or
                 s in l["location"].lower() or
                 s in l["niche"].lower()]
    if status:
        leads = [l for l in leads if l["status"] == status]
    if niche:
        leads = [l for l in leads if l["niche"] == niche]
    if location:
        leads = [l for l in leads if l["location"] == location]

    total = len(leads)
    total_pages = math.ceil(total / per_page) if total > 0 else 1
    start = (page - 1) * per_page
    page_leads = leads[start:start + per_page]

    return {
        "leads": page_leads,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "filters": {
            "statuses": all_statuses,
            "niches": all_niches,
            "locations": all_locations,
        },
    }


@app.get("/api/hot-leads")
async def get_hot_leads():
    """Return leads that have replied — the hot prospects."""
    headers, rows = _get_all_leads()
    if not headers:
        return {"leads": []}

    c = _col_map(headers)
    reply_idx = c.get("Reply Received", -1)

    hot = []
    for row_idx, r in enumerate(rows, start=2):
        if _safe(r, reply_idx) == "Yes":
            hot.append({
                "row_num": row_idx,
                "business_name": _safe(r, c.get("Business Name", 0)),
                "niche": _safe(r, c.get("Niche", 1)),
                "location": _safe(r, c.get("Location", 2)),
                "email": _safe(r, c.get("Email", 6)),
                "phone": _safe(r, c.get("Phone", 4)),
                "website": _safe(r, c.get("Website", 5)),
                "status": _safe(r, c.get("Status", 15)) or "Replied",
                "sent_date": _safe(r, c.get("Email Sent Date", 11)),
                "reply_content": _safe(r, c.get("Reply Content", -1)),
            })

    return {"leads": hot}


@app.post("/api/leads/{row_num}/status")
async def update_lead_status(row_num: int, request: Request):
    """Update a lead's status (Closed, In Progress, etc.)."""
    body = await request.json()
    new_status = body.get("status", "")

    if not new_status:
        return JSONResponse({"error": "Status is required"}, status_code=400)

    try:
        sheet = get_sheet("Leads")
        headers = sheet.row_values(1)
        col = {h: i + 1 for i, h in enumerate(headers)}
        status_col = col.get("Status")

        if not status_col:
            return JSONResponse({"error": "Status column not found"}, status_code=400)

        sheet.update_cell(row_num, status_col, new_status)
        return {"success": True, "row": row_num, "status": new_status}

    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
