from rich.console import Console
from rich.table import Table
from rich.panel import Panel
import json
import os

console = Console()
STATE_FILE = os.path.join(os.path.dirname(__file__), "warmup_state.json")

def view_warmup_stats():
    if not os.path.exists(STATE_FILE):
        console.print("[yellow]No warmup state found yet. Start the warmup process first.[/yellow]")
        return
        
    try:
        with open(STATE_FILE, "r") as f:
            state = json.load(f)
    except Exception as e:
        console.print(f"[red]Error loading state: {e}[/red]")
        return
        
    accounts = state.get("accounts", {})
    if not accounts:
        console.print("[yellow]No accounts have started warmup yet.[/yellow]")
        return
        
    table = Table(title="Email Warmup Statistics", show_lines=True)
    table.add_column("Account", style="cyan")
    table.add_column("Warmup Day", style="magenta", justify="center")
    table.add_column("Sent Today", style="green", justify="right")
    table.add_column("Daily Limit", style="yellow", justify="right")
    table.add_column("Est. Days to Ready", style="blue", justify="right")
    
    total_sent_today = 0
    total_accounts = len(accounts)
    ready_accounts = 0
    
    for acct, data in accounts.items():
        day = data.get("warmup_day", 1)
        sent = data.get("sent_today", 0)
        
        daily_limit = min(90, 5 + (day - 1) * 2)
        total_sent_today += sent
        
        if daily_limit >= 90:
            ready_accounts += 1
            est_days_str = "[green]Ready[/green]"
        else:
            # Limit = 5 + (day - 1) * 2
            # Needs to reach day 44 to hit 90 limit (since 5 + 43 * 2 = 91)
            days_remaining = max(0, 44 - day)
            est_days_str = str(days_remaining)
            
        table.add_row(
            acct, 
            str(day), 
            str(sent), 
            str(daily_limit), 
            est_days_str
        )
        
    console.print(Panel.fit(
        f"""[bold]🔥 Warmup Summary[/bold]
        
Total accounts in warmup: [cyan]{total_accounts}[/cyan]
Accounts ready for cold outreach: [green]{ready_accounts}[/green]
Total warmup emails sent today: [green]{total_sent_today}[/green]
""", title="Warmup Status"
    ))
    
    console.print(table)

if __name__ == "__main__":
    view_warmup_stats()
