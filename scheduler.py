import schedule
import time
import logging
from datetime import datetime

LOG_FILE = "scheduler_log.txt"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("scheduler")


def _run_task(name, func):
    logger.info(f"Starting task: {name}")
    start = time.time()
    try:
        func()
        elapsed = round(time.time() - start, 1)
        logger.info(f"Completed task: {name} ({elapsed}s)")
    except Exception as e:
        logger.error(f"Task failed: {name} — {e}")


def morning_tasks():
    from agents.sender import send_bulk_emails
    _run_task("Send Bulk Emails", send_bulk_emails)


def evening_tasks():
    from agents.reply_checker import check_replies
    from agents.followup import send_followups
    _run_task("Check Replies", check_replies)
    _run_task("Send Follow-ups", send_followups)


def night_tasks():
    from agents.email_extractor import extract_all_emails
    _run_task("Extract Emails", extract_all_emails)


def start_daily_scheduler():
    logger.info("=" * 60)
    logger.info("Daily Auto-Scheduler Started")
    logger.info(f"System time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("Schedule:")
    logger.info("  09:00 — Send bulk emails")
    logger.info("  18:00 — Check replies + Send follow-ups")
    logger.info("  23:00 — Extract emails from websites")
    logger.info("=" * 60)

    schedule.every().day.at("09:00").do(morning_tasks)
    schedule.every().day.at("18:00").do(evening_tasks)
    schedule.every().day.at("23:00").do(night_tasks)

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    start_daily_scheduler()
