from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich import print as rprint
import schedule
import time

console = Console()

def show_menu():
    console.print(Panel.fit(
        """[bold cyan]🤖 AI Outreach Automation Agent[/bold cyan]
        
[yellow]Current Campaign:[/yellow] {goal}
[yellow]Target Niches:[/yellow] {niches}
[yellow]Gmail Accounts:[/yellow] {accounts} active ({capacity} emails/day)

[bold]Choose an option:[/bold]
[green]1[/green] → Scrape businesses from Google Maps
[green]2[/green] → Extract emails from websites  
[green]3[/green] → Personalize emails with AI
[green]4[/green] → Send bulk emails
[green]5[/green] → Send follow ups
[green]6[/green] → Run FULL pipeline (Scrape → Extract → Personalize → Send)
[green]7[/green] → Change campaign goal
[green]8[/green] → View stats
[green]9[/green] → Start auto scheduler
[green]10[/green] → A/B test angles
[green]11[/green] → Open Dashboard
[green]12[/green] → Start email warmup (runs continuously)
[green]13[/green] → Run pipeline: Extract emails → Personalize → Send
[green]14[/green] → Run pipeline: Personalize → Send
[green]15[/green] → Run pipeline: Send only
[green]16[/green] → Run pipeline: Extract emails → Personalize
[green]17[/green] → Run pipeline: Scrape → Extract emails only
[green]18[/green] → Check for replies
[green]19[/green] → Start daily auto-scheduler (9AM/6PM/11PM)
[green]0[/green] → Exit
        """.format(
            goal=__import__('config').CAMPAIGN['goal'],
            niches=', '.join(__import__('config').CAMPAIGN['target_niches'][:3]),
            accounts=len(__import__('config').GMAIL_ACCOUNTS),
            capacity=len(__import__('config').GMAIL_ACCOUNTS) * __import__('config').EMAILS_PER_ACCOUNT_PER_DAY
        ),
        title="[bold]Outreach Agent[/bold]",
        border_style="cyan"
    ))

def change_campaign():
    """Allow user to change campaign settings dynamically."""
    import config
    
    console.print("\n[bold]Change Campaign Goal:[/bold]")
    console.print("[1] Freelancing (AI services)")
    console.print("[2] SaaS product")
    console.print("[3] Custom")
    
    choice = Prompt.ask("Select", choices=["1", "2", "3"])
    
    if choice == "1":
        config.CAMPAIGN["goal"] = "freelancing"
        console.print("[green]✅ Campaign set to: Freelancing[/green]")
    elif choice == "2":
        config.CAMPAIGN["goal"] = "saas"
        desc = Prompt.ask("Describe your SaaS product")
        config.CAMPAIGN["product_description"] = desc
        console.print("[green]✅ Campaign set to: SaaS[/green]")
    elif choice == "3":
        config.CAMPAIGN["goal"] = "custom"
        prompt = Prompt.ask("Enter your custom email prompt")
        config.CAMPAIGN["custom_prompt"] = prompt
        console.print("[green]✅ Campaign set to: Custom[/green]")

def view_stats():
    """Show campaign statistics with multi-account breakdown."""
    from connectors.sheets import get_sheet
    from config import GMAIL_ACCOUNTS, EMAILS_PER_ACCOUNT_PER_DAY
    from rich.table import Table
    from datetime import datetime
    import math
    
    sheet = get_sheet("Leads")
    all_rows = sheet.get_all_values()
    
    if len(all_rows) <= 1:
        console.print("[yellow]No data yet![/yellow]")
        return
    
    headers = all_rows[0]
    rows = all_rows[1:]
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    # Basic counts
    total = len(rows)
    with_email = sum(1 for r in rows if len(r) > 6 and r[6])
    sent = sum(1 for r in rows if len(r) > 10 and r[10] == "Yes")
    replied = sum(1 for r in rows if len(r) > 12 and r[12] == "Yes")
    
    # Count unsent leads (email exists, not yet sent)
    remaining = sum(
        1 for r in rows
        if len(r) > 6 and r[6]  # has email
        and (len(r) <= 10 or r[10] != "Yes")  # not sent
    )
    
    # Today's per-account breakdown
    sent_today_total = 0
    per_account_today = {}
    
    try:
        sent_date_idx = headers.index("Email Sent Date")
        sent_from_idx = headers.index("Sent From") if "Sent From" in headers else -1
    except ValueError:
        sent_date_idx = -1
        sent_from_idx = -1
    
    if sent_date_idx >= 0:
        for r in rows:
            date_val = r[sent_date_idx] if len(r) > sent_date_idx else ""
            if date_val.startswith(today_str):
                sent_today_total += 1
                if sent_from_idx >= 0:
                    from_val = r[sent_from_idx] if len(r) > sent_from_idx else "unknown"
                    per_account_today[from_val] = per_account_today.get(from_val, 0) + 1
    
    # Capacity calculation
    active_accounts = len(GMAIL_ACCOUNTS)
    total_capacity = active_accounts * EMAILS_PER_ACCOUNT_PER_DAY
    remaining_capacity_today = total_capacity - sent_today_total
    daily_rate = total_capacity if total_capacity > 0 else 1
    est_days = math.ceil(remaining / daily_rate) if remaining > 0 else 0
    
    # Main stats panel
    console.print(Panel.fit(f"""
[bold]📊 Campaign Stats[/bold]

Total leads scraped:      [cyan]{total}[/cyan]
Emails found:             [cyan]{with_email}[/cyan]
Emails sent (all time):   [green]{sent}[/green]
Replies received:         [yellow]{replied}[/yellow]
Reply rate:               [yellow]{round(replied/sent*100 if sent > 0 else 0, 1)}%[/yellow]

[bold]📬 Today's Sending[/bold]
Sent today:               [green]{sent_today_total}[/green]
Remaining leads to send:  [cyan]{remaining}[/cyan]
Total capacity today:     [cyan]{total_capacity}[/cyan] ({active_accounts} accounts × {EMAILS_PER_ACCOUNT_PER_DAY})
Remaining capacity today: [cyan]{max(remaining_capacity_today, 0)}[/cyan]
Estimated days to finish: [yellow]{est_days}[/yellow] day{'s' if est_days != 1 else ''}
    """))
    
    # Per-account table
    if per_account_today:
        table = Table(title="Today's Per-Account Breakdown", show_lines=True)
        table.add_column("Account", style="cyan")
        table.add_column("Sent Today", style="green", justify="right")
        table.add_column("Remaining", style="yellow", justify="right")
        
        for acct_email, count in sorted(per_account_today.items()):
            remaining_for_acct = max(EMAILS_PER_ACCOUNT_PER_DAY - count, 0)
            table.add_row(acct_email, str(count), str(remaining_for_acct))
        
        # Show accounts not used yet today
        for acct in GMAIL_ACCOUNTS:
            if acct["user"] not in per_account_today:
                table.add_row(acct["user"], "0", str(EMAILS_PER_ACCOUNT_PER_DAY))
        
        console.print(table)

def run_full_pipeline():
    """Runs complete pipeline: scrape → extract → personalize → send"""
    from agents.scraper import scrape_businesses
    from agents.email_extractor import extract_all_emails
    from agents.personalizer import personalize_all_leads
    from agents.sender import send_bulk_emails
    
    console.print("\n[bold cyan]🚀 Running Full Pipeline...[/bold cyan]\n")
    
    console.print("[bold]Step 1/4: Scraping businesses...[/bold]")
    scrape_businesses()
    
    console.print("\n[bold]Step 2/4: Extracting emails...[/bold]")
    extract_all_emails()
    
    console.print("\n[bold]Step 3/4: Personalizing emails...[/bold]")
    personalize_all_leads()
    
    console.print("\n[bold]Step 4/4: Sending emails...[/bold]")
    send_bulk_emails()
    
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def run_pipeline_13():
    from agents.email_extractor import extract_all_emails
    from agents.personalizer import personalize_all_leads
    from agents.sender import send_bulk_emails
    console.print("\n[bold cyan]🚀 Running Pipeline (Extract → Personalize → Send)...[/bold cyan]\n")
    console.print("[bold]Step 1/3: Extracting emails...[/bold]")
    extract_all_emails()
    console.print("\n[bold]Step 2/3: Personalizing emails...[/bold]")
    personalize_all_leads()
    console.print("\n[bold]Step 3/3: Sending emails...[/bold]")
    send_bulk_emails()
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def run_pipeline_14():
    from agents.personalizer import personalize_all_leads
    from agents.sender import send_bulk_emails
    console.print("\n[bold cyan]🚀 Running Pipeline (Personalize → Send)...[/bold cyan]\n")
    console.print("[bold]Step 1/2: Personalizing emails...[/bold]")
    personalize_all_leads()
    console.print("\n[bold]Step 2/2: Sending emails...[/bold]")
    send_bulk_emails()
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def run_pipeline_15():
    from agents.sender import send_bulk_emails
    console.print("\n[bold cyan]🚀 Running Pipeline (Send only)...[/bold cyan]\n")
    console.print("[bold]Step 1/1: Sending emails...[/bold]")
    send_bulk_emails()
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def run_pipeline_16():
    from agents.email_extractor import extract_all_emails
    from agents.personalizer import personalize_all_leads
    console.print("\n[bold cyan]🚀 Running Pipeline (Extract → Personalize)...[/bold cyan]\n")
    console.print("[bold]Step 1/2: Extracting emails...[/bold]")
    extract_all_emails()
    console.print("\n[bold]Step 2/2: Personalizing emails...[/bold]")
    personalize_all_leads()
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def run_pipeline_17():
    from agents.scraper import scrape_businesses
    from agents.email_extractor import extract_all_emails
    console.print("\n[bold cyan]🚀 Running Pipeline (Scrape → Extract)...[/bold cyan]\n")
    console.print("[bold]Step 1/2: Scraping businesses...[/bold]")
    scrape_businesses()
    console.print("\n[bold]Step 2/2: Extracting emails...[/bold]")
    extract_all_emails()
    console.print("\n[bold green]✅ Pipeline complete![/bold green]")

def start_scheduler():
    """Runs the pipeline automatically every day."""
    console.print("[cyan]Starting auto scheduler...[/cyan]")
    console.print("[yellow]Pipeline will run daily at 9:00 AM[/yellow]")
    console.print("[yellow]Follow ups will run daily at 10:00 AM[/yellow]")
    console.print("Press Ctrl+C to stop\n")
    
    from agents.followup import send_followups
    
    schedule.every().day.at("09:00").do(run_full_pipeline)
    schedule.every().day.at("10:00").do(send_followups)
    
    while True:
        schedule.run_pending()
        time.sleep(60)

def main():
    while True:
        show_menu()
        choice = Prompt.ask("\nEnter choice",
                           choices=[str(i) for i in range(20)])
        
        if choice == "0":
            console.print("[yellow]Goodbye![/yellow]")
            break
        elif choice == "1":
            from agents.scraper import scrape_businesses
            scrape_businesses()
        elif choice == "2":
            from agents.email_extractor import extract_all_emails
            extract_all_emails()
        elif choice == "3":
            from agents.personalizer import personalize_all_leads
            personalize_all_leads()
        elif choice == "4":
            from agents.sender import send_bulk_emails
            send_bulk_emails()
        elif choice == "5":
            from agents.followup import send_followups
            send_followups()
        elif choice == "6":
            run_full_pipeline()
        elif choice == "7":
            change_campaign()
        elif choice == "8":
            view_stats()
        elif choice == "9":
            start_scheduler()
        elif choice == "10":
            from agents.sender import send_ab_test_emails
            send_ab_test_emails()
        elif choice == "11":
            import subprocess
            import webbrowser
            import threading
            console.print("[cyan]🌐 Starting dashboard at http://localhost:8050 ...[/cyan]")
            console.print("[yellow]Press Ctrl+C to stop the server and return to menu[/yellow]\n")
            def _open_browser():
                time.sleep(2)
                webbrowser.open("http://localhost:8050")
            threading.Thread(target=_open_browser, daemon=True).start()
            try:
                subprocess.run(["python", "-m", "uvicorn", "dashboard.app:app",
                               "--host", "0.0.0.0", "--port", "8050", "--reload"])
            except KeyboardInterrupt:
                console.print("\n[yellow]Dashboard stopped.[/yellow]")
        elif choice == "12":
            from warmup.warmer import run_warmup_cycle
            try:
                run_warmup_cycle()
            except KeyboardInterrupt:
                console.print("\n[yellow]Warmup stopped.[/yellow]")
        elif choice == "13":
            run_pipeline_13()
        elif choice == "14":
            run_pipeline_14()
        elif choice == "15":
            run_pipeline_15()
        elif choice == "16":
            run_pipeline_16()
        elif choice == "17":
            run_pipeline_17()
        elif choice == "18":
            from agents.reply_checker import check_replies
            check_replies()
        elif choice == "19":
            from scheduler import start_daily_scheduler
            console.print("[cyan]Starting daily auto-scheduler...[/cyan]")
            console.print("[yellow]  09:00 AM → Send bulk emails[/yellow]")
            console.print("[yellow]  06:00 PM → Check replies + Send follow-ups[/yellow]")
            console.print("[yellow]  11:00 PM → Extract emails from websites[/yellow]")
            console.print("Press Ctrl+C to stop\n")
            try:
                start_daily_scheduler()
            except KeyboardInterrupt:
                console.print("\n[yellow]Scheduler stopped.[/yellow]")

if __name__ == "__main__":
    main()
