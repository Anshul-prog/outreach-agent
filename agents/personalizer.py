from openai import OpenAI
from config import OPENAI_API_KEY, CAMPAIGN
from connectors.sheets import get_sheet
from rich.console import Console
import requests
from bs4 import BeautifulSoup
import re
import json
import time

console = Console()
client = OpenAI(api_key=OPENAI_API_KEY)


# ── International location keywords ──────────────────────────────

INTERNATIONAL_KEYWORDS = [
    "usa", "uk", "uae", "us", "united states", "london",
    "new york", "dubai", "singapore", "australia", "canada"
]


# ── Language style detection ─────────────────────────────────────

def get_language_style(location):
    """
    Takes a location string and returns the matching language style
    from CAMPAIGN['location_language_map'].

    Priority:
    1. Exact match in location_language_map (case insensitive)
    2. If location contains international keywords → default_international
    3. Otherwise → default_india
    """
    if not location:
        return CAMPAIGN.get("location_language_map", {}).get(
            "default_india", "Hindi/English mix, friendly professional"
        )

    location_lower = location.lower().strip()
    lang_map = CAMPAIGN.get("location_language_map", {})

    # Check if any international keyword is present
    is_international = any(kw in location_lower for kw in INTERNATIONAL_KEYWORDS)

    # Try to match against known locations (case insensitive partial match)
    for key, style in lang_map.items():
        if key in ("default_india", "default_international"):
            continue
        if key in location_lower:
            return style

    # Fall back to defaults
    if is_international:
        return lang_map.get(
            "default_international", "English only, professional and concise"
        )
    return lang_map.get(
        "default_india", "Hindi/English mix, friendly professional"
    )


# ── Lead context scraping ─────────────────────────────────────────

def scrape_lead_context(business_name, website, location):
    """
    Scrapes the business website and LinkedIn before personalizing.
    Returns a dict with keys: website_content, linkedin_content, signals
    """
    context = {
        "website_content": "",
        "linkedin_content": "",
        "signals": []
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    # ── 1. Scrape business website (homepage + /about) ──
    if website:
        url = website if website.startswith("http") else "https://" + website
        pages = [url, url.rstrip("/") + "/about", url.rstrip("/") + "/about-us"]

        collected_text = []
        for page_url in pages:
            try:
                resp = requests.get(page_url, headers=headers, timeout=8, verify=False)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")

                    # Remove scripts / styles
                    for tag in soup(["script", "style", "nav", "footer", "header"]):
                        tag.decompose()

                    text = soup.get_text(separator=" ", strip=True)
                    # Keep first 1500 chars per page
                    collected_text.append(text[:1500])
            except Exception:
                continue
            time.sleep(0.5)

        context["website_content"] = "\n---\n".join(collected_text)

        # Extract signals from website text
        full_text = " ".join(collected_text).lower()
        if any(w in full_text for w in ["hiring", "we're growing", "join our team"]):
            context["signals"].append("Company appears to be hiring/growing")
        if any(w in full_text for w in ["new launch", "announcing", "just launched", "coming soon"]):
            context["signals"].append("Recent product/service launch detected")
        if any(w in full_text for w in ["award", "recognized", "featured in"]):
            context["signals"].append("Company has awards or media mentions")

    # ── 2. Search for LinkedIn company page ──
    try:
        search_query = f"{business_name} {location} site:linkedin.com/company"
        search_url = f"https://www.google.com/search?q={requests.utils.quote(search_query)}&num=3"
        resp = requests.get(search_url, headers=headers, timeout=8)

        linkedin_url = None
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"]
                match = re.search(r"(https?://[a-z]+\.linkedin\.com/company/[^\s&\"]+)", href)
                if match:
                    linkedin_url = match.group(1).split("&")[0]
                    break

        # Scrape LinkedIn page if found
        if linkedin_url:
            try:
                li_resp = requests.get(linkedin_url, headers=headers, timeout=8)
                if li_resp.status_code == 200:
                    li_soup = BeautifulSoup(li_resp.text, "html.parser")
                    for tag in li_soup(["script", "style"]):
                        tag.decompose()
                    li_text = li_soup.get_text(separator=" ", strip=True)[:2000]
                    context["linkedin_content"] = li_text

                    # Extract LinkedIn signals
                    li_lower = li_text.lower()
                    # Team size
                    size_match = re.search(r"(\d[\d,]*)\s*(?:employees|team members|staff)", li_lower)
                    if size_match:
                        context["signals"].append(f"Team size: ~{size_match.group(1)} employees")
                    if "recently posted" in li_lower or "new post" in li_lower:
                        context["signals"].append("Active on LinkedIn (recent posts)")
            except Exception:
                pass

    except Exception as e:
        console.print(f"[dim]LinkedIn search skipped: {e}[/dim]")

    if not context["signals"]:
        context["signals"].append("No strong signals found – using niche/location defaults")

    return context


# ── Language style instruction block (injected into all prompts) ──

LANGUAGE_STYLE_BLOCK = """
Language style to use: {language_style}

Important: Write the email naturally in the specified language style.
For Hinglish: mix Hindi and English naturally like locals actually speak.
For regional languages: use common phrases from that language mixed with English.
For international: pure professional English only.
The tone and vocabulary should feel local and genuine, not translated.
"""


# ── Prompt templates (3 angles + reasoning + language style) ──────

GOAL_PROMPTS = {
    "freelancing": """
You are writing a cold outreach email for Anshul, founder of an AI automation
agency (website: anshul.my) that sells AI Agent Systems — fully automated AI
employees that replace entire business departments.

═══ AGENT TEAMS & PRICING ═══

Indian pricing:
- Sales Agent Team (₹12,000/mo): lead finding, outreach, qualification, demo booking, follow-up
- Customer Support Agent Team (₹10,000/mo): 24/7 support, complaint handling, appointment reminders, feedback
- Marketing Agent Team (₹10,000/mo): content creation, SEO, ad copy, analytics
- Operations Agent Team (₹8,000/mo): invoicing, onboarding, HR queries, compliance
- Full bundle (all 4 teams): ₹30,000/mo

International pricing: $500-1,500/month per agent team

Core pitch: Each agent team replaces an entire department, works 24/7, costs less
than hiring ONE employee.

═══ NICHE → AGENT TEAM MAPPING (MANDATORY) ═══

You MUST pitch ONLY the ONE agent team listed below for the lead's niche.
Never pitch all 4 teams. Never pitch a generic "AI solution."

- Real estate agent / property dealer / developer → Sales Agent Team (lead follow-up, qualification)
- Clinic / dental clinic / hospital → Customer Support Agent Team (appointment reminders, patient follow-up)
- Law firm → Operations Agent Team (invoicing, client onboarding, compliance tracking)
- CA firm / chartered accountant → Operations Agent Team (invoicing, onboarding, compliance)
- Coaching institute / tuition center → Sales Agent Team (lead qualification, follow-up)
- Marketing agency / digital marketing agency → pitch WHITE-LABELING our AI agents to their clients as an upsell
- Hotel → Customer Support Agent Team (reservations, guest feedback, review management)
- Restaurant → Customer Support Agent Team (reservations, feedback, review replies)
- E-commerce company / dropshipping → Customer Support Agent Team (order queries, returns, tracking)
- IT company / software company / startup / SaaS → Sales Agent Team (outreach, lead qualification)
- Manufacturing company → Operations Agent Team (invoicing, workflow automation)
- All other niches → pick the single most relevant agent team based on their biggest pain point

═══ PERSONALIZATION SIGNALS TO USE ═══

Look for these in the scraped context and use the FIRST one that matches:
- If hiring for a sales role → "I noticed you're hiring for sales — we can deliver the same output at 1/3 the cost with AI agents"
- If poor/inconsistent social media → reference their inconsistent posting
- If real estate → reference their specific city/area and local property market
- If clinic/hospital → reference appointment management specifically
- If website has awards/media → congratulate briefly, then pivot to pitch
- If growing/hiring → "Scaling teams is expensive — AI agents scale instantly"

═══ TARGET LEAD ═══

Business Name: {business_name}
Niche: {niche}
Location: {location}
Website: {website}
Website Content: {website_content}
LinkedIn Info: {linkedin_content}
Signals detected: {signals}
""" + LANGUAGE_STYLE_BLOCK + """

═══ EMAIL STRUCTURE RULES (ALL ANGLES) ═══

1. 4-6 sentences MAXIMUM. No long paragraphs. No bullet lists in the email body.
2. Open with ONE specific observation about THEIR business (not about you).
3. Pitch ONLY the ONE agent team mapped to their niche above.
4. Include the specific price for that one agent team.
5. CTA must be soft and conversational — pick the best fit:
   - "Would a 15-minute call make sense?"
   - "Want me to send a quick overview?"
   - "Worth a quick chat this week?"
6. Sign off as: Anshul | anshul.my
7. Subject line: short, curiosity-driven, NO spam words (free, guaranteed, act now).
8. For international leads: use ONLY professional English, no Hinglish ever.
9. For Indian leads: use the language style specified above.
10. NEVER be pushy. NEVER use "limited time" or urgency tactics.

═══ THREE ANGLES ═══

ANGLE A — Website-based: Reference something SPECIFIC found on their website
  (a product, a page, a team member, a service they offer) and connect it to
  the agent team you're pitching.

ANGLE B — Niche pain-point: Address their niche's #1 pain point directly.
  Use the niche→agent mapping above. Be specific about what the agent does
  for THEIR business type.

ANGLE C — Location & local market: Reference their city, local competition,
  or regional market context. Connect it to how the agent team gives them
  an edge locally.

═══ OUTPUT FORMAT ═══

Return ONLY valid JSON (no markdown, no explanation, no extra text):
{{
  "angle_a": {{"subject": "...", "body": "..."}},
  "angle_b": {{"subject": "...", "body": "..."}},
  "angle_c": {{"subject": "...", "body": "..."}},
  "reasoning": "Which agent team was chosen, why, which signals/observations were used for each angle"
}}
""",

    "saas": """
You are writing cold outreach emails for a SaaS product.

Product details:
{product_description}

Target business details:
Business Name: {business_name}
Niche: {niche}
Location: {location}

Context scraped from their website:
{website_content}

Context scraped from their LinkedIn:
{linkedin_content}

Signals detected:
{signals}
""" + LANGUAGE_STYLE_BLOCK + """
Write THREE different personalized cold email angles (each max 150 words):

ANGLE A – Website-based: Reference something specific found on their website.
ANGLE B – Pain-point: Address a specific business pain point for their niche.
ANGLE C – Local market: Reference their location or local market context.

Rules for ALL angles:
- Compelling subject line
- Show product value clearly
- CTA: start free trial or book demo

Return ONLY a JSON (no markdown, no explanation) in this exact format:
{{
  "angle_a": {{"subject": "...", "body": "..."}},
  "angle_b": {{"subject": "...", "body": "..."}},
  "angle_c": {{"subject": "...", "body": "..."}},
  "reasoning": "one line explaining which signals were used and why"
}}
""",

    "custom": """
{custom_prompt}

Target business details:
Business Name: {business_name}
Niche: {niche}
Location: {location}
Website: {website}

Context scraped from their website:
{website_content}

Context scraped from their LinkedIn:
{linkedin_content}

Signals detected:
{signals}
""" + LANGUAGE_STYLE_BLOCK + """
Write THREE different personalized cold email angles (each max 150 words):

ANGLE A – Website-based: Reference something specific found on their website.
ANGLE B – Pain-point: Address a specific business pain point for their niche.
ANGLE C – Local market: Reference their location or local market context.

Return ONLY a JSON (no markdown, no explanation) in this exact format:
{{
  "angle_a": {{"subject": "...", "body": "..."}},
  "angle_b": {{"subject": "...", "body": "..."}},
  "angle_c": {{"subject": "...", "body": "..."}},
  "reasoning": "one line explaining which signals were used and why"
}}
"""
}


def personalize_email(business_name, niche, location, website=""):
    """
    Scrapes lead context then uses OpenAI to write 3 personalized
    email angles based on campaign goal.
    Returns (result_dict, reasoning) where result_dict has keys
    angle_a, angle_b, angle_c each with subject/body.
    """
    # Step 1: Scrape context
    console.print(f"[dim]  Scraping context for {business_name}...[/dim]")
    context = scrape_lead_context(business_name, website, location)

    # Step 2: Detect language style
    language_style = get_language_style(location)
    console.print(f"[dim]  Language style: {language_style}[/dim]")

    # Step 3: Build prompt
    goal = CAMPAIGN["goal"]
    prompt_template = GOAL_PROMPTS.get(goal, GOAL_PROMPTS["custom"])

    prompt = prompt_template.format(
        business_name=business_name,
        niche=niche,
        location=location,
        website=website or "N/A",
        website_content=context["website_content"][:2000] if context["website_content"] else "No website content available",
        linkedin_content=context["linkedin_content"][:1500] if context["linkedin_content"] else "No LinkedIn content available",
        signals=", ".join(context["signals"]),
        language_style=language_style,
        product_description=CAMPAIGN.get("product_description", ""),
        custom_prompt=CAMPAIGN.get("custom_prompt", "")
    )

    # Step 4: Call OpenAI
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=1500
        )

        content = response.choices[0].message.content.strip()
        content = content.replace("```json", "").replace("```", "").strip()
        result = json.loads(content)

        return result, result.get("reasoning", "")

    except Exception as e:
        console.print(f"[red]Personalization error: {e}[/red]")
        return None, None


# ── New column names for the 3 angles ────────────────────────────

ANGLE_COLUMNS = [
    "Subject A", "Body A",
    "Subject B", "Body B",
    "Subject C", "Body C",
    "Reasoning"
]


def _ensure_angle_columns(sheet, headers):
    """
    Adds the angle columns to the sheet header row if they don't exist.
    Returns the updated headers list.
    """
    missing = [col for col in ANGLE_COLUMNS if col not in headers]
    if missing:
        # Append missing column headers to the header row
        start_col = len(headers) + 1
        for j, col_name in enumerate(missing):
            sheet.update_cell(1, start_col + j, col_name)
        # Re-read headers
        headers = sheet.row_values(1)
    return headers


def personalize_all_leads():
    """
    Personalizes emails for all leads
    that have emails but haven't been sent yet.
    Now generates 3 angles per lead with reasoning.
    """
    sheet = get_sheet("Leads")
    all_rows = sheet.get_all_values()

    if len(all_rows) <= 1:
        console.print("[yellow]No leads found in sheet![/yellow]")
        return

    headers = all_rows[0]

    # Ensure angle columns exist
    headers = _ensure_angle_columns(sheet, headers)

    email_col = headers.index("Email") + 1
    sent_col = headers.index("Email Sent") + 1

    # Column indices for angles
    subj_a_col = headers.index("Subject A") + 1
    body_a_col = headers.index("Body A") + 1
    subj_b_col = headers.index("Subject B") + 1
    body_b_col = headers.index("Body B") + 1
    subj_c_col = headers.index("Subject C") + 1
    body_c_col = headers.index("Body C") + 1
    reasoning_col = headers.index("Reasoning") + 1

    processed = 0

    for i, row in enumerate(all_rows[1:], start=2):
        email = row[email_col - 1] if len(row) >= email_col else ""
        sent = row[sent_col - 1] if len(row) >= sent_col else ""

        if not email or sent == "Yes":
            continue

        # Skip if already personalized (Subject A exists)
        existing_subj_a = row[subj_a_col - 1] if len(row) >= subj_a_col else ""
        if existing_subj_a:
            continue

        business_name = row[0]
        niche = row[1]
        location = row[2]
        website = row[5] if len(row) > 5 else ""

        console.print(f"[cyan]Personalizing for {business_name}...[/cyan]")

        result, reasoning = personalize_email(
            business_name, niche, location, website
        )

        if result and "angle_a" in result:
            # Save all 3 angles + reasoning to sheet
            sheet.update_cell(i, subj_a_col, result["angle_a"].get("subject", ""))
            sheet.update_cell(i, body_a_col, result["angle_a"].get("body", ""))
            sheet.update_cell(i, subj_b_col, result["angle_b"].get("subject", ""))
            sheet.update_cell(i, body_b_col, result["angle_b"].get("body", ""))
            sheet.update_cell(i, subj_c_col, result["angle_c"].get("subject", ""))
            sheet.update_cell(i, body_c_col, result["angle_c"].get("body", ""))
            sheet.update_cell(i, reasoning_col, reasoning or "")

            processed += 1
            console.print(f"[green]✅ {business_name} (3 angles generated)[/green]")
            if reasoning:
                console.print(f"[dim]   Reasoning: {reasoning}[/dim]")
        else:
            console.print(f"[red]❌ Failed: {business_name}[/red]")

        time.sleep(1)

    console.print(f"\n[green]✅ Personalized {processed} leads (3 angles each)![/green]")
