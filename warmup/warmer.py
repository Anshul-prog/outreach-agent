import smtplib
import imaplib
import email
from email.message import EmailMessage
import random
import time
import json
import os
import re
from datetime import datetime, timedelta
from openai import OpenAI

import config

# Paths
STATE_FILE = os.path.join(os.path.dirname(__file__), "warmup_state.json")
LOG_FILE = os.path.join(os.path.dirname(__file__), "warmup_log.txt")

try:
    client = OpenAI(api_key=config.OPENAI_API_KEY)
except Exception as e:
    client = None

def log_msg(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted = f"[{timestamp}] {message}"
    print(formatted)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(formatted + "\n")
    except Exception:
        pass

def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"start_date": datetime.now().strftime("%Y-%m-%d"), "accounts": {}}

def save_state(state):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(state, f, indent=4)
    except Exception as e:
        log_msg(f"Failed to save state: {e}")

def generate_warmup_email(is_reply=False, previous_text=""):
    if not client:
        # Fallback if OpenAI fails or no key
        if is_reply:
            return "Sounds great, thanks for sharing! Let's catch up later."
        else:
            return "[WU] Hello there", "Hi, just checking in. Hope you're having a good day! Let's connect soon."

    try:
        if is_reply:
            prompt = f"Write a short, natural, human-like reply to this email: '{previous_text}'. Keep it casual, friendly, under 50 words. Do not include signature. Just the message body."
        else:
            prompt = "Write a short, natural human-like email conversation starter to a colleague or friend. Topics can be: work updates, weather, recommendations, casual chat. Max 100 words. Do not include placeholders like [Your Name]. Just the email content. Keep it very natural and not salesy."

        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a human writing a casual email."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7
        )
        body = response.choices[0].message.content.strip()
        
        if is_reply:
            return body
            
        # generate subject
        subject_response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "Extract a 2 to 4 word subject line for this email. Do not use quotes."},
                {"role": "user", "content": body}
            ],
            temperature=0.7
        )
        subject = subject_response.choices[0].message.content.strip()
        subject = subject.replace('"', '').replace("'", "")
        
        return f"[WU] {subject}", body
    except Exception as e:
        log_msg(f"OpenAI error: {e}")
        if is_reply:
            return "Got it, thanks!"
        else:
            return "[WU] Just saying hi", "Hope everything is going well. Let me know if you need anything."

def send_warmup_email(from_account, to_account, subject, body):
    msg = EmailMessage()
    msg.set_content(body)
    msg['Subject'] = subject
    msg['From'] = from_account['user']
    msg['To'] = to_account['user']

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(from_account['user'], from_account['password'])
        server.send_message(msg)

def get_text_from_email(msg):
    text = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            cdispo = str(part.get('Content-Disposition'))
            if ctype == 'text/plain' and 'attachment' not in cdispo:
                try:
                    text += part.get_payload(decode=True).decode(part.get_content_charset() or 'utf-8', errors='ignore')
                except:
                    pass
    else:
        try:
            text = msg.get_payload(decode=True).decode(msg.get_content_charset() or 'utf-8', errors='ignore')
        except:
            pass
    return text.strip()

def check_and_reply_inbox(account):
    user = account['user']
    password = account['password']
    replied_count = 0
    
    try:
        mail = imaplib.IMAP4_SSL('imap.gmail.com')
        mail.login(user, password)
    except Exception as e:
        log_msg(f"Failed to login IMAP for {user}: {e}")
        return 0

    # 1. Check Spam folder
    spam_folders = ['"[Gmail]/Spam"', 'Spam', 'Junk', '"[Gmail]/Junk"']
    spam_selected = False
    for folder in spam_folders:
        status, _ = mail.select(folder)
        if status == 'OK':
            spam_selected = True
            break
            
    if spam_selected:
        status, messages = mail.search(None, '(UNSEEN SUBJECT "[WU]")')
        if status == 'OK' and messages[0]:
            uids = messages[0].split()
            for uid in uids:
                res, data = mail.uid('COPY', uid, 'INBOX')
                if res == 'OK':
                    mail.uid('STORE', uid, '+FLAGS', '(\\Deleted)')
                    log_msg(f"Moved email {uid.decode()} from Spam to Inbox for {user}")
            mail.expunge()

    # 2. Check Inbox
    status, _ = mail.select('INBOX')
    if status == 'OK':
        status, messages = mail.search(None, '(UNSEEN SUBJECT "[WU]")')
        if status == 'OK' and messages[0]:
            uids = messages[0].split()
            for uid in uids:
                # Mark as read and flag
                mail.uid('STORE', uid, '+FLAGS', '(\\Seen)')
                mail.uid('STORE', uid, '+FLAGS', '(\\Flagged)')
                
                res, data = mail.uid('FETCH', uid, '(RFC822)')
                if res == 'OK':
                    raw_email = data[0][1]
                    msg = email.message_from_bytes(raw_email)
                    
                    from_header = msg.get('From', '')
                    match = re.search(r'<(.+?)>', from_header)
                    original_sender = match.group(1) if match else from_header
                    
                    if original_sender and '@' in original_sender:
                        original_body = get_text_from_email(msg)
                        reply_body = generate_warmup_email(is_reply=True, previous_text=original_body)
                        
                        original_subject = str(msg.get('Subject', ''))
                        reply_subject = original_subject if original_subject.lower().startswith('re:') else f"Re: {original_subject}"
                        
                        to_account_dummy = {'user': original_sender}
                        try:
                            send_warmup_email(account, to_account_dummy, reply_subject, reply_body)
                            replied_count += 1
                            log_msg(f"Replied to {original_sender} from {user}")
                        except Exception as e:
                            log_msg(f"Failed to reply to {original_sender} from {user}: {e}")
                        
                        time.sleep(random.randint(10, 30))

    try:
        mail.close()
        mail.logout()
    except:
        pass
        
    return replied_count

def run_warmup_cycle():
    log_msg("Starting Email Warmup System...")
    
    accounts = config.GMAIL_ACCOUNTS
    if not accounts:
        log_msg("No accounts found in config. Please add GMAIL_USER_1 etc. to .env")
        return

    log_msg(f"Loaded {len(accounts)} accounts for warmup.")

    while True:
        today_str = datetime.now().strftime("%Y-%m-%d")
        state = load_state()
        all_done_for_today = True
        
        for account in accounts:
            acct_user = account["user"]
            
            if acct_user not in state["accounts"]:
                state["accounts"][acct_user] = {
                    "warmup_day": 1,
                    "sent_today": 0,
                    "last_run_date": today_str
                }
                
            acct_state = state["accounts"][acct_user]
            
            if acct_state["last_run_date"] != today_str:
                acct_state["warmup_day"] += 1
                acct_state["sent_today"] = 0
                acct_state["last_run_date"] = today_str
                
            # Limit logic: start 5, +2 every day, max 90
            daily_limit = min(90, 5 + (acct_state["warmup_day"] - 1) * 2)
            remaining = daily_limit - acct_state["sent_today"]
            
            if remaining > 0:
                all_done_for_today = False
                num_to_send = min(3, remaining) # send up to 3 per cycle
                
                log_msg(f"{acct_user} sending {num_to_send} emails (Day {acct_state['warmup_day']}, Sent {acct_state['sent_today']}/{daily_limit})")
                
                for _ in range(num_to_send):
                    other_accounts = [a for a in accounts if a["user"] != acct_user]
                    if not other_accounts:
                        continue
                    to_account = random.choice(other_accounts)
                    
                    try:
                        subject, body = generate_warmup_email()
                        send_warmup_email(account, to_account, subject, body)
                        acct_state["sent_today"] += 1
                        save_state(state)
                        log_msg(f"Sent warmup: {acct_user} -> {to_account['user']} (Subject: {subject})")
                    except Exception as e:
                        log_msg(f"Error sending warmup from {acct_user}: {e}")
                    
                    time.sleep(random.randint(30, 120))
            
            # Check inbox and reply
            try:
                replied_count = check_and_reply_inbox(account)
                if replied_count > 0:
                    log_msg(f"Account {acct_user} read and replied to {replied_count} warmup emails.")
            except Exception as e:
                log_msg(f"Error checking inbox for {acct_user}: {e}")
                
        if all_done_for_today:
            now = datetime.now()
            tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            sleep_seconds = (tomorrow - now).total_seconds() + 60
            log_msg(f"All accounts hit daily limits. Sleeping for {sleep_seconds/3600:.2f} hours until next day.")
            time.sleep(sleep_seconds)
        else:
            log_msg("Cycle complete. Waiting 5 minutes before next cycle...")
            time.sleep(300)
