import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from connectors.sheets import get_sheet
from config import GMAIL_ACCOUNTS, EMAILS_PER_ACCOUNT_PER_DAY, CAMPAIGN
from rich.console import Console
from rich.table import Table
from datetime import datetime
import time
import random
import json
import os

console = Console()

# ── Column name for tracking which account sent the email ────────

SENT_FROM_COLUMN = "Sent From"

# ── Sender progress file (resume across runs) ───────────────────

PROGRESS_FILE = os.path.join(os.path.dirname(__file__), "../sender_progress.json")

SENDER_CHUNK_SIZE = 500


def _load_sender_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r") as f:
            return json.load(f).get("last_row", 2)
    return 2


def _save_sender_progress(row):
    with open(PROGRESS_FILE, "w") as f:
        json.dump({"last_row": row}, f)


def _ensure_sent_from_column(sheet, headers):
    """
    Adds the 'Sent From' column header if it doesn't exist.
    Returns the updated headers list.
    """
    if SENT_FROM_COLUMN not in headers:
        col = len(headers) + 1
        sheet.update_cell(1, col, SENT_FROM_COLUMN)
        headers = sheet.row_values(1)
    return headers


def _get_today_counts(sheet, headers):
    """
    Reads the last 2000 rows of the sheet in a single API call to count
    how many emails each account sent today. Recent sends are always near
    the bottom, so this avoids scanning the entire sheet.
    Returns a dict: { "account@gmail.com": count, ... }
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    counts = {}

    try:
        sent_date_col = headers.index("Email Sent Date")
        sent_from_col = headers.index(SENT_FROM_COLUMN)
    except ValueError:
        return counts

    total_cols = len(headers)
    if total_cols <= 26:
        col_letter = chr(ord('A') + total_cols - 1)
    else:
        col_letter = chr(ord('A') + (total_cols - 1) // 26 - 1) + chr(ord('A') + (total_cols - 1) % 26)

    try:
        row_count = sheet.row_count
        start = max(2, row_count - 1999)
        range_str = f"A{start}:{col_letter}{row_count}"

        time.sleep(2)
        rows = sheet.get(range_str)
        if not rows:
            return counts

        for row in rows:
            date_val = row[sent_date_col] if len(row) > sent_date_col else ""
            from_val = row[sent_from_col] if len(row) > sent_from_col else ""

            if date_val.startswith(today_str) and from_val:
                counts[from_val] = counts.get(from_val, 0) + 1
    except Exception as e:
        console.print(f"[dim]Today-counts lookup failed, starting fresh: {e}[/dim]")
        return {}

    return counts


def _build_account_queue(today_counts):
    """
    Returns a list of available accounts that haven't hit their daily limit.
    Each entry: { "user": ..., "password": ..., "sent_today": int }
    """
    queue = []
    for acct in GMAIL_ACCOUNTS:
        sent = today_counts.get(acct["user"], 0)
        if sent < EMAILS_PER_ACCOUNT_PER_DAY:
            queue.append({
                "user": acct["user"],
                "password": acct["password"],
                "sent_today": sent
            })
    return queue


def send_email_with_account(to_email, subject, body, account):
    """
    Sends a single email via Gmail SMTP using a specific account.
    """
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{CAMPAIGN['sender_name']} <{account['user']}>"
        msg["To"] = to_email

        text_part = MIMEText(body, "plain", "utf-8")
        msg.attach(text_part)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(account["user"], account["password"])
            server.sendmail(account["user"], to_email, msg.as_string())

        return True

    except Exception as e:
        console.print(f"[red]Send error ({account['user']}): {e}[/red]")
        return False


def send_bulk_emails():
    """
    Sends personalized emails (defaults to Angle A) to all unsent leads.
    Loads data in chunks of 500 rows to avoid RAM issues on small VMs.
    Tracks progress in sender_progress.json and resumes across runs.
    Round-robins through multiple Gmail accounts, 90 emails per account/day.
    """
    if not GMAIL_ACCOUNTS:
        console.print("[red]No Gmail accounts configured! Add accounts to .env[/red]")
        return

    sheet = get_sheet("Leads")

    # Read only the header row
    headers = sheet.row_values(1)
    if not headers:
        console.print("[yellow]No leads found![/yellow]")
        return

    # Ensure 'Sent From' column exists
    headers = _ensure_sent_from_column(sheet, headers)
    headers = sheet.row_values(1)

    email_col = headers.index("Email")
    sent_col = headers.index("Email Sent")
    sent_date_col = headers.index("Email Sent Date")
    status_col = headers.index("Status")
    sent_from_col = headers.index(SENT_FROM_COLUMN)

    # Use Angle A columns if available, fall back to legacy
    try:
        subject_col = headers.index("Subject A")
        body_col = headers.index("Body A")
    except ValueError:
        try:
            subject_col = headers.index("Email Subject")
            body_col = headers.index("Email Body")
        except ValueError:
            console.print("[red]No personalized emails found! Run personalizer first.[/red]")
            return

    # Build column letter for range queries
    total_cols = len(headers)
    if total_cols <= 26:
        col_letter = chr(ord('A') + total_cols - 1)
    else:
        col_letter = chr(ord('A') + (total_cols - 1) // 26 - 1) + chr(ord('A') + (total_cols - 1) % 26)

    # Build account queue based on today's counts (chunked)
    today_counts = _get_today_counts(sheet, headers)
    account_queue = _build_account_queue(today_counts)

    if not account_queue:
        console.print("[yellow]All accounts have hit their daily limit (90 each)![/yellow]")
        return

    total_capacity = sum(EMAILS_PER_ACCOUNT_PER_DAY - a["sent_today"] for a in account_queue)
    console.print(f"\n[bold cyan]📬 Sending Emails[/bold cyan]")
    console.print(f"[dim]Active accounts: {len(account_queue)} | Remaining capacity: {total_capacity}[/dim]")

    # Resume from last saved position
    start_row = _load_sender_progress()
    console.print(f"[dim]Resuming from row {start_row}[/dim]\n")

    account_idx = 0
    sent_total = 0
    per_account_sent = {a["user"]: 0 for a in account_queue}
    daily_limit = CAMPAIGN["emails_per_day"]
    hit_limit = False
    all_done = True

    while not hit_limit:
        end_row = start_row + SENDER_CHUNK_SIZE - 1
        range_str = f"A{start_row}:{col_letter}{end_row}"
        chunk = sheet.get(range_str)

        if not chunk:
            break

        for row_offset, row in enumerate(chunk):
            sheet_row = start_row + row_offset

            if sent_total >= daily_limit:
                console.print(f"[yellow]Campaign daily limit of {daily_limit} reached![/yellow]")
                hit_limit = True
                all_done = False
                break

            if not account_queue:
                console.print("[yellow]All accounts exhausted for today![/yellow]")
                hit_limit = True
                all_done = False
                break

            email = row[email_col] if len(row) > email_col else ""
            sent = row[sent_col] if len(row) > sent_col else ""
            subject = row[subject_col] if len(row) > subject_col else ""
            body = row[body_col] if len(row) > body_col else ""

            if sent == "Yes" or not email or not subject or not body:
                _save_sender_progress(sheet_row + 1)
                continue

            current_account = account_queue[account_idx % len(account_queue)]
            business_name = row[0] if row else "Unknown"

            console.print(
                f"[cyan]Sending to {business_name} ({email}) "
                f"via {current_account['user']}...[/cyan]"
            )

            success = send_email_with_account(email, subject, body, current_account)

            if success:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                sheet.update_cell(sheet_row, sent_col + 1, "Yes")
                sheet.update_cell(sheet_row, sent_date_col + 1, now_str)
                sheet.update_cell(sheet_row, status_col + 1, "Contacted")
                sheet.update_cell(sheet_row, sent_from_col + 1, current_account["user"])

                sent_total += 1
                current_account["sent_today"] += 1
                per_account_sent[current_account["user"]] += 1

                console.print(
                    f"[green]✅ Sent to {business_name} "
                    f"({current_account['sent_today']}/{EMAILS_PER_ACCOUNT_PER_DAY})[/green]"
                )

                if current_account["sent_today"] >= EMAILS_PER_ACCOUNT_PER_DAY:
                    console.print(
                        f"[yellow]⚡ {current_account['user']} hit {EMAILS_PER_ACCOUNT_PER_DAY} — switching account[/yellow]"
                    )
                    account_queue.remove(current_account)
                    if not account_queue:
                        _save_sender_progress(sheet_row + 1)
                        console.print("[yellow]All accounts exhausted for today![/yellow]")
                        hit_limit = True
                        all_done = False
                        break
                    account_idx = account_idx % len(account_queue)
                else:
                    account_idx = (account_idx + 1) % len(account_queue)
            else:
                sheet.update_cell(sheet_row, status_col + 1, "Send Failed")
                console.print(f"[red]❌ Failed: {business_name}[/red]")
                account_idx = (account_idx + 1) % len(account_queue)

            _save_sender_progress(sheet_row + 1)

            delay = random.randint(30, 60)
            console.print(f"[dim]  Waiting {delay}s...[/dim]")
            time.sleep(delay)

        if hit_limit:
            break

        if len(chunk) < SENDER_CHUNK_SIZE:
            break

        start_row = end_row + 1
        time.sleep(1)

    # If we processed everything without hitting a limit, reset to row 2
    if all_done and not hit_limit:
        _save_sender_progress(2)
        console.print("[dim]All rows processed — progress reset to start.[/dim]")

    # Print summary
    console.print(f"\n[bold green]✅ Session Complete![/bold green]")
    console.print(f"[cyan]Total sent this session: {sent_total}[/cyan]")
    if per_account_sent:
        table = Table(title="Per-Account Breakdown", show_lines=True)
        table.add_column("Account", style="cyan")
        table.add_column("Sent This Session", style="green")
        for acct, count in per_account_sent.items():
            if count > 0:
                table.add_row(acct, str(count))
        console.print(table)

    remaining_queue = _build_account_queue(_get_today_counts(sheet, headers))
    remaining_cap = sum(EMAILS_PER_ACCOUNT_PER_DAY - a["sent_today"] for a in remaining_queue)
    if remaining_cap > 0:
        console.print(f"[dim]Remaining capacity today: {remaining_cap} emails[/dim]")
    else:
        console.print("[dim]All accounts fully used for today. Unsent leads will be picked up tomorrow.[/dim]")


def send_ab_test_emails():
    """
    A/B test mode: splits unsent leads into 3 equal groups
    and sends a different angle to each group.
    Group 1 → Angle A, Group 2 → Angle B, Group 3 → Angle C.
    Uses multi-account round-robin, same as send_bulk_emails.
    Tracks which angle was sent in the Notes column.
    """
    if not GMAIL_ACCOUNTS:
        console.print("[red]No Gmail accounts configured! Add accounts to .env[/red]")
        return

    sheet = get_sheet("Leads")
    all_rows = sheet.get_all_values()

    if len(all_rows) <= 1:
        console.print("[yellow]No leads found![/yellow]")
        return

    headers = all_rows[0]

    # Ensure 'Sent From' column exists
    headers = _ensure_sent_from_column(sheet, headers)
    all_rows = sheet.get_all_values()
    headers = all_rows[0]

    email_col = headers.index("Email")
    sent_col = headers.index("Email Sent")
    sent_date_col = headers.index("Email Sent Date")
    status_col = headers.index("Status")
    notes_col = headers.index("Notes")
    sent_from_col = headers.index(SENT_FROM_COLUMN)

    # Ensure angle columns exist
    try:
        subj_a_col = headers.index("Subject A")
        body_a_col = headers.index("Body A")
        subj_b_col = headers.index("Subject B")
        body_b_col = headers.index("Body B")
        subj_c_col = headers.index("Subject C")
        body_c_col = headers.index("Body C")
    except ValueError:
        console.print("[red]No angle columns found! Run personalizer first.[/red]")
        return

    # Build account queue
    today_counts = _get_today_counts(sheet, headers)
    account_queue = _build_account_queue(today_counts)

    if not account_queue:
        console.print("[yellow]All accounts have hit their daily limit![/yellow]")
        return

    # Collect all sendable leads
    sendable = []
    for i, row in enumerate(all_rows[1:], start=2):
        email = row[email_col] if len(row) > email_col else ""
        sent = row[sent_col] if len(row) > sent_col else ""
        subj_a = row[subj_a_col] if len(row) > subj_a_col else ""

        if email and sent != "Yes" and subj_a:
            sendable.append((i, row))

    if not sendable:
        console.print("[yellow]No unsent leads with personalized angles found![/yellow]")
        return

    # Define angle configs: (label, subject_col_idx, body_col_idx) — 0-indexed
    angles = [
        ("Angle A", subj_a_col, body_a_col),
        ("Angle B", subj_b_col, body_b_col),
        ("Angle C", subj_c_col, body_c_col),
    ]

    daily_limit = CAMPAIGN["emails_per_day"]
    sent_today = 0
    account_idx = 0
    angle_counts = {"Angle A": 0, "Angle B": 0, "Angle C": 0}

    console.print(f"\n[bold cyan]🧪 A/B Test Mode[/bold cyan]")
    console.print(f"[dim]Splitting {len(sendable)} leads into 3 groups...[/dim]")
    console.print(f"[dim]Active accounts: {len(account_queue)}[/dim]\n")

    for idx, (row_num, row) in enumerate(sendable):
        if sent_today >= daily_limit:
            console.print(f"[yellow]Daily limit of {daily_limit} reached![/yellow]")
            break

        if not account_queue:
            console.print("[yellow]All accounts exhausted for today![/yellow]")
            break

        # Round-robin angle assignment
        angle_label, s_col, b_col = angles[idx % 3]

        email = row[email_col]
        subject = row[s_col] if len(row) > s_col else ""
        body = row[b_col] if len(row) > b_col else ""

        if not subject or not body:
            console.print(f"[yellow]⚠️ {row[0]}: {angle_label} is empty, skipping[/yellow]")
            continue

        current_account = account_queue[account_idx % len(account_queue)]
        business_name = row[0]

        console.print(
            f"[cyan]Sending {angle_label} to {business_name} ({email}) "
            f"via {current_account['user']}...[/cyan]"
        )

        success = send_email_with_account(email, subject, body, current_account)

        if success:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            sheet.update_cell(row_num, sent_col + 1, "Yes")
            sheet.update_cell(row_num, sent_date_col + 1, now_str)
            sheet.update_cell(row_num, status_col + 1, "Contacted")
            sheet.update_cell(row_num, notes_col + 1, f"A/B Test: {angle_label}")
            sheet.update_cell(row_num, sent_from_col + 1, current_account["user"])

            sent_today += 1
            current_account["sent_today"] += 1
            angle_counts[angle_label] += 1

            console.print(
                f"[green]✅ {angle_label} sent to {business_name} "
                f"({current_account['sent_today']}/{EMAILS_PER_ACCOUNT_PER_DAY})[/green]"
            )

            if current_account["sent_today"] >= EMAILS_PER_ACCOUNT_PER_DAY:
                console.print(
                    f"[yellow]⚡ {current_account['user']} hit limit — switching[/yellow]"
                )
                account_queue.remove(current_account)
                if not account_queue:
                    console.print("[yellow]All accounts exhausted![/yellow]")
                    break
                account_idx = account_idx % len(account_queue)
            else:
                account_idx = (account_idx + 1) % len(account_queue)
        else:
            sheet.update_cell(row_num, status_col + 1, "Send Failed")
            console.print(f"[red]❌ Failed: {business_name}[/red]")
            account_idx = (account_idx + 1) % len(account_queue)

        delay = random.randint(30, 60)
        console.print(f"[dim]  Waiting {delay}s...[/dim]")
        time.sleep(delay)

    console.print(f"\n[bold green]✅ A/B Test Complete![/bold green]")
    console.print(f"[cyan]  Angle A sent: {angle_counts['Angle A']}[/cyan]")
    console.print(f"[cyan]  Angle B sent: {angle_counts['Angle B']}[/cyan]")
    console.print(f"[cyan]  Angle C sent: {angle_counts['Angle C']}[/cyan]")
    console.print(f"[dim]Check 'Notes' and 'Sent From' columns to see details.[/dim]")
