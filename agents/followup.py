from openai import OpenAI
from connectors.sheets import get_sheet
from agents.sender import send_email
from config import OPENAI_API_KEY, CAMPAIGN
from rich.console import Console
from datetime import datetime, timedelta
import time

console = Console()
client = OpenAI(api_key=OPENAI_API_KEY)

def generate_followup(business_name, niche, followup_number):
    """
    Generates a follow up email using OpenAI.
    """
    prompt = f"""
Write a brief follow up email #{followup_number} for:
Business: {business_name}
Niche: {niche}
Goal: {CAMPAIGN['goal']}
Sender: {CAMPAIGN['sender_name']} from {CAMPAIGN['sender_website']}

Rules:
- Max 80 words
- Reference that we emailed before
- Different angle than first email
- Friendly not pushy
- Clear CTA

Return ONLY JSON with "subject" and "body" keys.
"""
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=300
        )
        
        import json
        content = response.choices[0].message.content.strip()
        content = content.replace("```json", "").replace("```", "").strip()
        result = json.loads(content)
        return result.get("subject", ""), result.get("body", "")
        
    except Exception as e:
        console.print(f"[red]Follow up error: {e}[/red]")
        return None, None

def send_followups():
    """
    Automatically sends follow up emails to leads
    who haven't replied after configured days.
    """
    sheet = get_sheet("Leads")
    all_rows = sheet.get_all_values()
    
    if len(all_rows) <= 1:
        return
    
    headers = all_rows[0]
    
    email_col = headers.index("Email") + 1
    sent_col = headers.index("Email Sent") + 1
    sent_date_col = headers.index("Email Sent Date") + 1
    reply_col = headers.index("Reply Received") + 1
    fu1_col = headers.index("Follow Up 1 Sent") + 1
    fu2_col = headers.index("Follow Up 2 Sent") + 1
    
    followup_days = CAMPAIGN["followup_after_days"]
    max_followups = CAMPAIGN["max_followups"]
    sent_count = 0
    
    for i, row in enumerate(all_rows[1:], start=2):
        email = row[email_col - 1] if len(row) >= email_col else ""
        sent = row[sent_col - 1] if len(row) >= sent_col else ""
        sent_date = row[sent_date_col - 1] if len(row) >= sent_date_col else ""
        replied = row[reply_col - 1] if len(row) >= reply_col else ""
        fu1 = row[fu1_col - 1] if len(row) >= fu1_col else ""
        fu2 = row[fu2_col - 1] if len(row) >= fu2_col else ""
        
        # Skip if not sent, already replied, or max followups done
        if sent != "Yes" or replied == "Yes":
            continue
        
        if not sent_date:
            continue
        
        try:
            sent_datetime = datetime.strptime(sent_date, "%Y-%m-%d %H:%M")
        except:
            continue
        
        days_passed = (datetime.now() - sent_datetime).days
        
        business_name = row[0]
        niche = row[1]
        
        # Follow up 1
        if fu1 != "Yes" and days_passed >= followup_days and max_followups >= 1:
            console.print(f"[cyan]Follow up 1: {business_name}[/cyan]")
            subject, body = generate_followup(business_name, niche, 1)
            if subject and body:
                success = send_email(email, subject, body)
                if success:
                    sheet.update_cell(i, fu1_col, "Yes")
                    sent_count += 1
                    console.print(f"[green]✅ Follow up 1 sent: {business_name}[/green]")
            time.sleep(30)
        
        # Follow up 2
        elif fu1 == "Yes" and fu2 != "Yes" and days_passed >= (followup_days * 2) and max_followups >= 2:
            console.print(f"[cyan]Follow up 2: {business_name}[/cyan]")
            subject, body = generate_followup(business_name, niche, 2)
            if subject and body:
                success = send_email(email, subject, body)
                if success:
                    sheet.update_cell(i, fu2_col, "Yes")
                    sent_count += 1
                    console.print(f"[green]✅ Follow up 2 sent: {business_name}[/green]")
            time.sleep(30)
    
    console.print(f"\n[green]✅ Sent {sent_count} follow ups![/green]")
