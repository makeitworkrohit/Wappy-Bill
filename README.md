# Wappy Bill

A WhatsApp-based GST billing bot. Send messages on WhatsApp, get a GST invoice PDF back — no app, no dashboard, just chat.

Built on FastAPI + MongoDB + Twilio (WhatsApp sandbox). Currently designed to run locally on your machine. Multi-user / cloud deployment is in progress.

---

## What it does

- Walks you through creating a GST invoice over WhatsApp chat
- Auto-fetches buyer details from GSTIN (via Appyflow API)
- Calculates CGST/SGST (state) or IGST (inter-state)
- Generates a PDF invoice and sends it back to the WhatsApp number

---

## Stack

- Python / FastAPI
- MongoDB Atlas (free tier works)
- Twilio WhatsApp Sandbox
- ReportLab (PDF generation)
- ngrok (to expose local server to the internet)

---

## Run locally

### 1. Clone and install

```bash
git clone https://github.com/makeitworkrohit/Wappy-Bill.git
cd Wappy-Bill

python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
```

### 2. Set up environment variables

```bash
copy .env.example .env
```

Open `.env` and fill in:

| Variable | Where to get it |
|---|---|
| `MONGO_URI` | MongoDB Atlas > Connect > Drivers |
| `PUBLIC_URL` | Your ngrok URL (e.g. `https://xxxx.ngrok-free.app`) |
| `APPYFLOW_API_KEY` | appyflow.in (for GSTIN lookup) |
| `DEFAULT_BUSINESS_ID` | A slug you choose, e.g. `my_shop` |
| `TWILIO_ACCOUNT_SID` | console.twilio.com > Account Info |
| `TWILIO_AUTH_TOKEN` | console.twilio.com > Account Info |
| `TWILIO_WHATSAPP_NUMBER` | Leave default unless you have your own |

### 3. Initialise the database

```bash
python migrate.py
```

Edit the fallback values in `migrate.py` (business name, GSTIN) before running if you have no existing seller document in MongoDB.

### 4. Start the server

```bash
# Terminal 1
uvicorn app.main:app --reload --port 8000

# Terminal 2
ngrok http 8000
```

Copy the ngrok HTTPS URL and paste it as `PUBLIC_URL` in `.env`.

### 5. Connect Twilio sandbox

1. Go to console.twilio.com > Messaging > Try it out > WhatsApp
2. Set the webhook URL to `https://YOUR_NGROK_URL/webhook` (HTTP POST)
3. From your WhatsApp, send the join message shown in the Twilio sandbox page
4. Send `1` to start creating a bill

---

## Project structure

```
app/
  config.py        central env var loader (all secrets go through here)
  database.py      MongoDB connection
  main.py          FastAPI app + Twilio / Meta webhook handlers
  bot.py           conversation flow and billing logic
  session.py       per-user session state
  pdf_generator.py PDF invoice generation
migrate.py         one-time DB setup script
.env.example       copy this to .env and fill in your values
```

---

## Status

Cloud-ready. Runs locally with ngrok for development, or deploy to Google Cloud Run for production — anyone can use it by scanning the Twilio QR code.

---

## Deploy to Google Cloud Run

Skip ngrok entirely. Get a permanent HTTPS URL that's always on.

### Prerequisites

1. A Google Cloud account with billing enabled ([cloud.google.com](https://cloud.google.com))
2. Install the [gcloud CLI](https://cloud.google.com/sdk/docs/install)
3. Log in and set your project:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

### Deploy (one command)

```bash
gcloud run deploy wappy-bill \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars MONGO_URI="your_mongo_uri",APPYFLOW_API_KEY="your_key",DEFAULT_BUSINESS_ID="your_bid",TWILIO_ACCOUNT_SID="your_sid",TWILIO_AUTH_TOKEN="your_token",TWILIO_WHATSAPP_NUMBER="whatsapp:+14155238886"
```

On first run, it will ask to enable Cloud Build + Artifact Registry — say yes.

### After deploy

1. Copy the URL it gives you (e.g. `https://wappy-bill-xxxxx-el.a.run.app`)
2. Run this to set `PUBLIC_URL`:
```bash
gcloud run services update wappy-bill \
  --region asia-south1 \
  --update-env-vars PUBLIC_URL="https://wappy-bill-xxxxx-el.a.run.app"
```
3. Go to [Twilio Console](https://console.twilio.com) → Messaging → WhatsApp sandbox
4. Set webhook URL to `https://wappy-bill-xxxxx-el.a.run.app/webhook`
5. Done. Anyone scans the QR code and it just works.

### Cost

Cloud Run free tier covers ~2 million requests/month. For a WhatsApp bot, you'll likely pay $0.

---

## License

MIT

