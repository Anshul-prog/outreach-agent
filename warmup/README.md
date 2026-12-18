# Automated Email Warmup System

This module handles an automated, peer-to-peer email warmup strategy for your Google Workspace accounts. It sends and replies to generated conversational emails to improve email deliverability and avoid spam filters.

## How it works

1. All accounts (up to 20) are loaded from the `.env` file (`GMAIL_USER_1` through `GMAIL_USER_20`).
2. Accounts exchange conversational emails powered by OpenAI.
3. Every time an account receives a warmup email, it marks it as read, flags it, moves it out of Spam (if necessary), and sends a reply.
4. The volume scales up automatically (starts at 5/day, +2 every 3 days, max 40/day).
5. State and history are stored locally in `warmup_state.json` and `warmup_log.txt`.

## Running Locally

To run the continuous warmup process locally, start the main tool and choose option `12`:

```bash
python main.py
```

To view the dashboard and stats, run:

```bash
python warmup/warmup_stats.py
```

## Deploying on Render (Free Tier 24/7)

To keep the warmup cycle running 24/7 without keeping your PC on, you can deploy it as a **Background Worker** on [Render.com](https://render.com/).

### Steps

1. Push your code to a GitHub repository.
2. Sign up / log into Render.
3. Click **New +** and select **Background Worker**.
4. Connect your GitHub repository.
5. Fill in the deployment details:
    - **Name**: `outreach-warmup` (or any name)
    - **Environment**: `Python 3`
    - **Build Command**: `pip install -r requirements.txt`
    - **Start Command**: `python -c "from warmup.warmer import run_warmup_cycle; run_warmup_cycle()"`
6. Choose the **Free** instance type.
7. Under **Advanced**, click **Add Environment Variables** and add all your credentials from your `.env` file:
    - `OPENAI_API_KEY`
    - `GMAIL_USER_1`, `GMAIL_APP_PASSWORD_1`, etc.
8. Click **Create Background Worker**.

### Important Notes for Render

- **Ephemeral Storage**: Render's free tier uses an ephemeral file system, meaning the `warmup_state.json` file might get reset upon deployment or server restarts. If you need persistent state across restarts, you can add a **Render Disk** (paid feature), but even on the free tier, the system will self-correct over time based on the active logic.
