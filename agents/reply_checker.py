import imaplib
import email
from email.header import decode_header
from connectors.sheets import get_sheet
from config import GMAIL_ACCOUNTS
from rich.console import Console
from datetime import datetime
import time
import json
import os
import re

console = Console()

STATE_FILE = os.path.join(os.path.dirname(__file__), "../reply_checker_state.json")

CHUNK_SIZE = 500
MAX_RETRIES = 3
RETRY_DELAY = 30


def _load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f).get("processed_ids", []))
    return set()


def _save_state(processed_ids):
    with open(STATE_FILE, "w") as f:
        json.dump({"processed_ids": list(processed_ids)}, f)


def _decode_header_value(value):
    if not value:
        return ""
    decoded_parts = decode_header(value)
    result = []
    for part, charset in decoded_parts:
        if isinstance(part, bytes):
            result.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            result.append(part)
    return " ".join(result)


def _extract_email_address(from_header):
    if not from_header:
        return ""
    match = re.search(r"<([^>]+)>", from_header)
    if match:
        return match.group(1).lower().strip()
    if "@" in from_header:
        return from_header.strip().lower()
    return ""


def _get_body_text(msg):
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/plain":
                try:
                    charset = part.get_content_charset() or "utf-8"
                    return part.get_payload(decode=True).decode(charset, errors="replace")
                except Exception:
                    return ""
    else:
        try:
            charset = msg.get_content_charset() or "utf-8"
            return msg.get_payload(decode=True).decode(charset, errors="replace")
        except Exception:
            return ""
    return ""


def _check_account_replies(account, processed_ids):
    """
    Connects to one Gmail account via IMAP and finds reply emails.
    Returns a list of dicts: [{sender, date, body_preview, msg_id}, ...]
    """
    replies = []
    user = account["user"]
    password = account["password"]

    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(user, password)
    except Exception as e:
        console.print(f"[red]IMAP login failed for {user}: {e}[/red]")
        return replies

    try:
        mail.select("INBOX")
        status, msg_ids = mail.search(None, '(SUBJECT "Re:")')

        if status != "OK" or not msg_ids[0]:
            console.print(f"[dim]  {user}: no replies in inbox[/dim]")
            mail.logout()
            return replies

        id_list = msg_ids[0].split()
        console.print(f"[dim]  {user}: found {len(id_list)} reply threads to check[/dim]")

        for msg_id in id_list:
            uid_key = f"{user}:{msg_id.decode()}"
            if uid_key in processed_ids:
                continue

            try:
                status, msg_data = mail.fetch(msg_id, "(RFC822)")
                if status != "OK":
                    continue

                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                from_header = _decode_header_value(msg.get("From", ""))
                sender_email = _extract_email_address(from_header)

                if not sender_email or sender_email == user.lower():
                    processed_ids.add(uid_key)
                    continue

                date_header = msg.get("Date", "")
                try:
                    parsed_date = email.utils.parsedate_to_datetime(date_header)
                    date_str = parsed_date.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    date_str = date_header[:20] if date_header else "Unknown"

                body = _get_body_text(msg)
                body_preview = body[:500].strip() if body else ""

                replies.append({
                    "sender": sender_email,
                    "date": date_str,
                    "body_preview": body_preview,
                    "uid_key": uid_key,
                })
            except Exception as e:
                console.print(f"[dim]  Error parsing message {msg_id}: {e}[/dim]")
                continue

    except Exception as e:
        console.print(f"[red]IMAP error for {user}: {e}[/red]")
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return replies


def _build_email_to_row_map(sheet, headers):
    """
    Reads the sheet in chunks of 500 rows and builds a dict
    mapping email addresses to their sheet row numbers.
    """
    email_col = headers.index("Email")

    total_cols = len(headers)
    if total_cols <= 26:
        col_letter = chr(ord('A') + total_cols - 1)
    else:
        col_letter = chr(ord('A') + (total_cols - 1) // 26 - 1) + chr(ord('A') + (total_cols - 1) % 26)

    email_map = {}
    start = 2
    while True:
        end = start + CHUNK_SIZE - 1
        range_str = f"A{start}:{col_letter}{end}"
        chunk = sheet.get(range_str)
        if not chunk:
            break

        for offset, row in enumerate(chunk):
            row_email = row[email_col].strip().lower() if len(row) > email_col and row[email_col] else ""
            if row_email:
                email_map[row_email] = start + offset

        if len(chunk) < CHUNK_SIZE:
            break
        start = end + 1
        time.sleep(1)

    return email_map


def _ensure_reply_columns(sheet, headers):
    if "Reply Received" not in headers:
        col = len(headers) + 1
        sheet.update_cell(1, col, "Reply Received")
        headers = sheet.row_values(1)
    if "Reply Content" not in headers:
        col = len(headers) + 1
        sheet.update_cell(1, col, "Reply Content")
        headers = sheet.row_values(1)
    return headers


def _update_sheet_with_retry(sheet, row, col, value):
    for attempt in range(MAX_RETRIES):
        try:
            sheet.update_cell(row, col, value)
            return True
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                console.print(f"[dim]  Sheet update failed (attempt {attempt + 1}), retrying in {RETRY_DELAY}s: {e}[/dim]")
                time.sleep(RETRY_DELAY)
            else:
                console.print(f"[red]  Sheet update failed after {MAX_RETRIES} attempts: {e}[/red]")
                return False


def check_replies():
    """
    Checks all Gmail accounts for replies to cold emails,
    matches them to the Google Sheet, and updates status.
    """
    if not GMAIL_ACCOUNTS:
        console.print("[red]No Gmail accounts configured![/red]")
        return

    console.print(f"\n[bold cyan]📩 Checking Replies Across {len(GMAIL_ACCOUNTS)} Accounts[/bold cyan]\n")

    processed_ids = _load_state()
    initial_count = len(processed_ids)

    all_replies = []
    for i, account in enumerate(GMAIL_ACCOUNTS):
        console.print(f"[cyan]Checking {account['user']} ({i + 1}/{len(GMAIL_ACCOUNTS)})...[/cyan]")
        replies = _check_account_replies(account, processed_ids)
        all_replies.extend(replies)
        time.sleep(2)

    if not all_replies:
        console.print("\n[yellow]No new replies found across any account.[/yellow]")
        _save_state(processed_ids)
        return

    console.print(f"\n[green]Found {len(all_replies)} new replies. Matching to sheet...[/green]")

    sheet = get_sheet("Leads")
    time.sleep(2)
    headers = sheet.row_values(1)
    headers = _ensure_reply_columns(sheet, headers)
    headers = sheet.row_values(1)

    status_col = headers.index("Status") + 1
    notes_col = headers.index("Notes") + 1
    reply_col = headers.index("Reply Received") + 1
    reply_content_col = headers.index("Reply Content") + 1

    console.print("[dim]Building email lookup from sheet...[/dim]")
    time.sleep(1)
    email_map = _build_email_to_row_map(sheet, headers)
    console.print(f"[dim]Loaded {len(email_map)} email addresses from sheet[/dim]")

    updated = 0
    not_found = 0

    for reply in all_replies:
        sender = reply["sender"]
        row_num = email_map.get(sender)

        if not row_num:
            not_found += 1
            processed_ids.add(reply["uid_key"])
            continue

        note_preview = reply["body_preview"][:100].replace("\n", " ").replace("\r", "")
        note_text = f"Replied on {reply['date']}: {note_preview}"

        existing_notes = ""
        try:
            existing_row = sheet.row_values(row_num)
            existing_notes = existing_row[notes_col - 1] if len(existing_row) >= notes_col else ""
        except Exception:
            pass

        if existing_notes:
            note_text = f"{existing_notes} | {note_text}"

        reply_body = reply["body_preview"][:500].replace("\n", " ").replace("\r", "")

        ok1 = _update_sheet_with_retry(sheet, row_num, reply_col, "Yes")
        ok2 = _update_sheet_with_retry(sheet, row_num, status_col, "Replied")
        ok3 = _update_sheet_with_retry(sheet, row_num, notes_col, note_text)
        ok4 = _update_sheet_with_retry(sheet, row_num, reply_content_col, reply_body)

        if ok1 and ok2 and ok3 and ok4:
            updated += 1
            console.print(f"[green]✅ Reply from {sender} → row {row_num} updated[/green]")
        else:
            console.print(f"[red]❌ Failed to update sheet for {sender}[/red]")

        processed_ids.add(reply["uid_key"])
        _save_state(processed_ids)
        time.sleep(1)

    new_ids = len(processed_ids) - initial_count
    console.print(f"\n[bold green]✅ Reply Check Complete![/bold green]")
    console.print(f"[cyan]Total replies found: {len(all_replies)}[/cyan]")
    console.print(f"[cyan]New replies updated in sheet: {updated}[/cyan]")
    if not_found:
        console.print(f"[dim]Replies from unknown senders (not in sheet): {not_found}[/dim]")
    console.print(f"[dim]New message IDs processed: {new_ids}[/dim]")
