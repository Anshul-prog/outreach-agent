# AI Outreach Automation Agent

A complete, standalone AI-powered outreach automation tool that scrapes leads from Google Maps, extracts emails, personalizes cold emails using OpenAI, and sends them via Gmail. 

## Features

- **Scraper**: Find businesses on Google Maps by niche and location.
- **Email Extractor**: Visit business websites to find contact emails.
- **AI Personalizer**: Generate highly personalized cold emails based on business details.
- **Sender**: Automate sending emails with configurable daily limits.
- **Follow-ups**: Automatically send follow-up emails for non-replies.
- **Google Sheets Integration**: Tracks all leads, email statuses, and follow-ups.

## Setup Instructions

### 1. Prerequisites
- Python 3.8+
- Create a `.env` file from the `.env` template.

```bash
pip install -r requirements.txt
```

### 2. How to get Google Maps API key
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project or select an existing one.
3. Go to **APIs & Services** > **Library**.
4. Enable the **Places API**.
5. Go to **APIs & Services** > **Credentials**.
6. Click **Create Credentials** > **API Key**.
7. Copy the key and add it to `.env` as `GOOGLE_MAPS_API_KEY`.

### 3. How to set up Google Sheets credentials
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Enable the **Google Sheets API** and **Google Drive API**.
3. Go to **Credentials** > **Create Credentials** > **Service Account**.
4. Create the service account and download the JSON key file.
5. Rename the file to `google_credentials.json` and place it in the project root (`outreach-agent/`).
6. Create a new Google Sheet and get its ID from the URL (e.g., `https://docs.google.com/spreadsheets/d/<GOOGLE_SHEET_ID>/edit`).
7. Add the `GOOGLE_SHEET_ID` to `.env`.
8. Share the Google Sheet with the email address found inside `google_credentials.json` (give it Editor access).

### 4. How to set up Gmail App Password
1. Go to your Google Account settings.
2. Navigate to **Security**.
3. Ensure **2-Step Verification** is enabled.
4. Under 2-Step Verification, find **App passwords** (or search for "App passwords" in the search bar).
5. Generate a new app password for "Mail" and your device.
6. Copy the 16-character password.
7. Add your email to `GMAIL_USER` and the password to `GMAIL_APP_PASSWORD` in `.env`.

### 5. OpenAI API Key
1. Go to [OpenAI API keys](https://platform.openai.com/api-keys).
2. Create a new secret key.
3. Add it to `.env` as `OPENAI_API_KEY`.

## How to run the tool

Simply run the main script to start the interactive CLI:

```bash
python main.py
```

From there, you can choose options 1 through 6 to run individual steps or the full pipeline. You can also start the auto scheduler.

## How to change campaign from freelancing to SaaS

You have two ways to change the campaign:
1. **Interactive**: Run `python main.py` and choose option `7` (Change campaign goal). Follow the prompts to select "SaaS product" and enter the description.
2. **Manual**: Open `config.py` and modify the `CAMPAIGN` dictionary directly:
   ```python
   CAMPAIGN = {
       "goal": "saas",
       "product_description": "Our AI analytics dashboard helps clinics reduce patient no-shows by 40%...",
       # ... other settings
   }
   ```
