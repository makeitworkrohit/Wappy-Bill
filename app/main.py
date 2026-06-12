from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
import os
import requests

from app.bot import handle_message
from app.database import businesses_col
from app.config import (
    DEFAULT_BUSINESS_ID,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_WHATSAPP_NUMBER,
    META_VERIFY_TOKEN,
    PUBLIC_URL,
)

app = FastAPI()

# Serve generated PDFs as static files
os.makedirs("generated_bills", exist_ok=True)
app.mount("/bills", StaticFiles(directory="generated_bills"), name="bills")


@app.get("/")
def root():
    return {"status": "Billing Bot Running (Multi-Tenant)"}


# ══════════════════════════════════════════════════════════
# ── TWILIO WEBHOOK (current sandbox) ─────────────────────
# ══════════════════════════════════════════════════════════

@app.post("/webhook")
async def twilio_webhook(request: Request):
    """Handle incoming WhatsApp messages from Twilio sandbox."""
    try:
        form_data = await request.form()
        from_number = form_data.get("From", "")
        body = form_data.get("Body", "")

        # Twilio sends 'whatsapp:+91xxxxxxxxxx' — strip the prefix
        phone = from_number.replace("whatsapp:", "")
        msg = body.strip()

        if not msg:
            return Response(content="<Response></Response>", media_type="application/xml")

        # Look up business using DEFAULT_BUSINESS_ID from config
        default_bid = DEFAULT_BUSINESS_ID
        if not default_bid:
            print("WARNING: DEFAULT_BUSINESS_ID not set in .env")
            return Response(content="<Response></Response>", media_type="application/xml")

        business = businesses_col.find_one({"business_id": default_bid})
        if not business:
            print(f"WARNING: Business '{default_bid}' not found in database")
            return Response(content="<Response></Response>", media_type="application/xml")

        handle_message(business, phone, msg)

    except Exception as e:
        print(f"Error processing Twilio webhook: {e}")

    return Response(content="<Response></Response>", media_type="application/xml")


# ══════════════════════════════════════════════════════════
# ── META CLOUD API WEBHOOK (future / multi-tenant) ───────
# ══════════════════════════════════════════════════════════

@app.get("/meta-webhook")
async def meta_verify(request: Request):
    """Meta webhook verification endpoint."""
    params = dict(request.query_params)
    verify_token = META_VERIFY_TOKEN
    if params.get("hub.verify_token") == verify_token:
        challenge = params.get("hub.challenge", "0")
        return Response(content=challenge, media_type="text/plain")
    return {"error": "Invalid verify token"}


@app.post("/meta-webhook")
async def meta_webhook(request: Request):
    """Handle incoming WhatsApp messages from Meta Cloud API.
    Routes to the correct business using phone_number_id from metadata.
    """
    data = await request.json()
    try:
        entry = data.get("entry", [{}])[0]
        changes = entry.get("changes", [{}])[0]
        value = changes.get("value", {})

        if "messages" not in value:
            return {"status": "ok"}

        # Identify business by phone_number_id
        metadata = value.get("metadata", {})
        phone_number_id = metadata.get("phone_number_id")

        if not phone_number_id:
            print("WARNING: No phone_number_id in Meta webhook")
            return {"status": "ok"}

        business = businesses_col.find_one({"phone_number_id": phone_number_id})
        if not business:
            print(f"WARNING: No business found for phone_number_id={phone_number_id}")
            return {"status": "ok"}

        msg = value["messages"][0]
        phone = msg["from"]

        # Handle text messages
        if msg["type"] == "text":
            body = msg["text"]["body"]
            handle_message(business, phone, body)

        # Handle interactive button replies
        elif msg["type"] == "interactive":
            if msg["interactive"]["type"] == "button_reply":
                body = msg["interactive"]["button_reply"]["id"]
                handle_message(business, phone, body)
            elif msg["interactive"]["type"] == "list_reply":
                body = msg["interactive"]["list_reply"]["id"]
                handle_message(business, phone, body)

    except Exception as e:
        print(f"Error processing Meta webhook: {e}")

    return {"status": "ok"}


# ══════════════════════════════════════════════════════════
# ── SEND PDF (Twilio fallback + Meta ready) ──────────────
# ══════════════════════════════════════════════════════════

def send_pdf_whatsapp(business, to, pdf_path, invoice_no, public_url):
    """Send invoice PDF via WhatsApp. Uses Meta if credentials exist, else Twilio."""
    filename = os.path.basename(pdf_path)

    # Build the media URL — include business_id subdirectory
    bid = business.get("business_id", "")
    media_url = f"{public_url}/bills/{bid}/{filename}"

    # Try Meta Cloud API first
    meta_token = business.get("whatsapp_token")
    meta_phone_id = business.get("phone_number_id")

    if meta_token and meta_phone_id:
        url = f"https://graph.facebook.com/v19.0/{meta_phone_id}/messages"
        headers = {
            "Authorization": f"Bearer {meta_token}",
            "Content-Type": "application/json"
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "document",
            "document": {
                "link": media_url,
                "filename": f"Invoice_{invoice_no}.pdf",
                "caption": f"📄 Invoice #{invoice_no} is ready."
            }
        }
        try:
            requests.post(url, json=payload, headers=headers)
        except Exception as e:
            print(f"Meta PDF send error: {e}")
        return

    # Fallback to Twilio
    from twilio.rest import Client
    account_sid = TWILIO_ACCOUNT_SID
    auth_token = TWILIO_AUTH_TOKEN
    twilio_number = TWILIO_WHATSAPP_NUMBER

    if not account_sid or not auth_token:
        print("Missing credentials for sending PDF")
        return

    try:
        client = Client(account_sid, auth_token)
        client.messages.create(
            from_=twilio_number,
            to=f"whatsapp:{to}",
            body=f"📄 Invoice #{invoice_no} is ready.",
            media_url=[media_url]
        )
    except Exception as e:
        print(f"Twilio PDF send error: {e}")