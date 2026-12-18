import requests
from bs4 import BeautifulSoup
import re
import json
import os
import time
import signal
from connectors.sheets import get_sheet
from rich.console import Console

console = Console()

PROGRESS_FILE = os.path.join(os.path.dirname(__file__), "../extractor_progress.json")


def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r") as f:
            return json.load(f).get("last_row", 2)
    return 2


def save_progress(row):
    with open(PROGRESS_FILE, "w") as f:
        json.dump({"last_row": row}, f)


def timeout_handler(signum, frame):
    raise Exception("Request timed out")


def extract_email_from_website(url):
    if not url:
        return None

    if not url.startswith("http"):
        url = "https://" + url

    pages_to_check = [
        url,
        url.rstrip("/") + "/contact",
        url.rstrip("/") + "/contact-us",
        url.rstrip("/") + "/about",
        url.rstrip("/") + "/about-us",
    ]

    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    found_emails = set()

    for page_url in pages_to_check:
        try:
            # Hard 5 second timeout using signal
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(5)

            response = requests.get(page_url, headers=headers, timeout=4, verify=False)
            signal.alarm(0)  # Cancel alarm if request succeeded

            text = response.text
            emails = re.findall(email_pattern, text)

            soup = BeautifulSoup(text, "html.parser")
            for link in soup.find_all("a", href=True):
                if "mailto:" in link["href"]:
                    email = link["href"].replace("mailto:", "").split("?")[0]
                    emails.append(email)

            skip = ["example.com", "domain.com", "email.com",
                    "yoursite.com", "sentry.io", "wixpress.com"]

            for email in emails:
                if not any(s in email for s in skip):
                    found_emails.add(email.lower().strip())

            if found_emails:
                break

        except Exception:
            signal.alarm(0)  # Always cancel alarm
            continue

        time.sleep(0.3)

    priority = ["gmail.com", "yahoo.com", "outlook.com"]
    for email in found_emails:
        for p in priority:
            if p in email:
                return email

    return list(found_emails)[0] if found_emails else None


def safe_update_cell(sheet, row, col, value, retries=5):
    for attempt in range(retries):
        try:
            sheet.update_cell(row, col, value)
            return True
        except Exception as e:
            if "503" in str(e) or "unavailable" in str(e).lower():
                wait = 30 * (attempt + 1)
                console.print(f"[yellow]Sheets unavailable, retrying in {wait}s...[/yellow]")
                time.sleep(wait)
            elif "429" in str(e) or "quota" in str(e).lower():
                console.print(f"[yellow]Rate limited, waiting 60s...[/yellow]")
                time.sleep(60)
            else:
                console.print(f"[red]Sheet error: {e}[/red]")
                return False
    return False


def extract_all_emails():
    sheet = get_sheet("Leads")
    all_rows = sheet.get_all_values()

    if len(all_rows) <= 1:
        console.print("[yellow]No leads found in sheet![/yellow]")
        return

    headers = all_rows[0]
    website_col = headers.index("Website") + 1
    email_col = headers.index("Email") + 1
    status_col = headers.index("Email Status") + 1

    start_row = load_progress()
    total_rows = len(all_rows)

    console.print(f"[cyan]Total leads: {total_rows - 1}[/cyan]")
    console.print(f"[cyan]Resuming from row: {start_row}[/cyan]")
    console.print(f"[cyan]Remaining: {total_rows - start_row}[/cyan]")

    updated = 0

    for i in range(start_row, total_rows + 1):
        row = all_rows[i - 1]

        # Skip if email already found
        if len(row) > email_col - 1 and row[email_col - 1]:
            save_progress(i + 1)
            continue

        # Skip if already processed
        status = row[status_col - 1] if len(row) >= status_col else ""
        if status in ["Not Found", "No Website"]:
            save_progress(i + 1)
            continue

        website = row[website_col - 1] if len(row) >= website_col else ""
        business_name = row[0] if row else ""

        console.print(f"[dim]Row {i}/{total_rows} — {business_name}[/dim]")

        if not website:
            safe_update_cell(sheet, i, status_col, "No Website")
            save_progress(i + 1)
            continue

        email = extract_email_from_website(website)

        if email:
            safe_update_cell(sheet, i, email_col, email)
            safe_update_cell(sheet, i, status_col, "Found")
            updated += 1
            console.print(f"[green]✅ {business_name}: {email}[/green]")
        else:
            safe_update_cell(sheet, i, status_col, "Not Found")
            console.print(f"[yellow]⚠️ {business_name}: No email[/yellow]")

        save_progress(i + 1)
        time.sleep(0.5)

    console.print(f"\n[green]✅ Extracted {updated} new emails![/green]")
    save_progress(2)