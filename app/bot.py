from app.session import get_session, update_session, reset_session, go_back_one_step
from app.database import products_col, businesses_col
from app.config import (
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_WHATSAPP_NUMBER,
    APPYFLOW_API_KEY,
    PUBLIC_URL,
)
from twilio.rest import Client
import requests
import os


# ── Message Sending (Twilio fallback + Meta ready) ────────
def _get_twilio_client():
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        return None
    return Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)


def send_message(business, to, body):
    """Send a WhatsApp text message.
    Uses Meta Cloud API if business has credentials, otherwise Twilio.
    """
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
            "type": "text",
            "text": {"body": body}
        }
        try:
            requests.post(url, json=payload, headers=headers)
        except Exception as e:
            print(f"Meta API error: {e}")
        return

    # Fallback to Twilio
    client = _get_twilio_client()
    if not client:
        print("No messaging credentials available")
        return

    twilio_number = TWILIO_WHATSAPP_NUMBER
    try:
        client.messages.create(
            from_=twilio_number,
            to=f"whatsapp:{to}",
            body=body
        )
    except Exception as e:
        print(f"Twilio error: {e}")


def send_options(business, to, body, options):
    """Send a numbered list of options as a text message."""
    text = "\n".join([f"{i+1}. {opt}" for i, opt in enumerate(options)])
    send_message(business, to, f"{body}\n\n{text}\n\nReply with a number.")


# ── Invoice Number Generation ─────────────────────────────
def generate_invoice_number(business_id):
    """Atomically increment invoice counter and return formatted invoice number."""
    result = businesses_col.find_one_and_update(
        {"business_id": business_id},
        {"$inc": {"invoice_counter": 1}},
        return_document=True
    )
    if not result:
        return "INV-001"

    prefix = result.get("invoice_prefix", "INV")
    counter = result.get("invoice_counter", 1)
    return f"{prefix}-{counter:03d}"


# ── GST Lookup (with cache) ────────────────────────────────
def fetch_gst_details(gstin):
    """Fetch company details from GSTIN.
    Checks MongoDB cache first to save API credits. On a cache miss,
    calls the Appyflow API and stores the result for future lookups.
    """
    from app.database import gstin_cache_col
    from datetime import datetime, timezone

    # ── 1. Check cache ──────────────────────────────────────
    cached = gstin_cache_col.find_one({"gstin": gstin})
    if cached:
        return {
            "name": cached["name"],
            "address": cached["address"],
            "status": cached.get("status", ""),
            "found": True,
            "cached": True,
        }

    # ── 2. Cache miss → call Appyflow API ───────────────────
    try:
        api_key = APPYFLOW_API_KEY
        if not api_key:
            return {"found": False}

        resp = requests.get(
            f"https://appyflow.in/api/verifyGST?gstNo={gstin}&key_secret={api_key}",
            timeout=10
        )
        if resp.status_code == 200:
            data = resp.json()
            if not data.get("error"):
                info = data.get("taxpayerInfo", {})
                if info and info.get("lgnm"):
                    name = info.get("tradeNam") or info.get("lgnm", "")

                    # Construct full address from the nested 'addr' dictionary
                    addr_parts = info.get("pradr", {}).get("addr", {})
                    if isinstance(addr_parts, dict):
                        parts = [
                            addr_parts.get("bno"),
                            addr_parts.get("bnm"),
                            addr_parts.get("st"),
                            addr_parts.get("loc"),
                            addr_parts.get("city"),
                            addr_parts.get("dst"),
                            addr_parts.get("stcd"),
                            addr_parts.get("pncd")
                        ]
                        address = ", ".join(p.strip() for p in parts if p and p.strip())
                    else:
                        address = str(addr_parts) if addr_parts else ""

                    status = info.get("sts", "")

                    # ── 3. Store in cache ───────────────────
                    gstin_cache_col.update_one(
                        {"gstin": gstin},
                        {"$set": {
                            "gstin": gstin,
                            "name": name,
                            "address": address,
                            "status": status,
                            "fetched_at": datetime.now(timezone.utc),
                        }},
                        upsert=True,
                    )

                    return {
                        "name": name,
                        "address": address,
                        "status": status,
                        "found": True,
                        "cached": False,
                    }
    except Exception:
        pass
    return {"found": False}


# ── GST Calculation ────────────────────────────────────────
def calculate_gst(products, sale_type):
    gross = sum(p["rate"] * p["qty"] for p in products)
    tax = sum((p["rate"] * p["qty"]) * (p["gst_rate"] / 100) for p in products)
    total = round(gross + tax, 2)
    if sale_type == "State Sale":
        return {
            "gross": round(gross, 2),
            "cgst": round(tax / 2, 2),
            "sgst": round(tax / 2, 2),
            "igst": 0,
            "grand_total": total
        }
    return {
        "gross": round(gross, 2),
        "cgst": 0,
        "sgst": 0,
        "igst": round(tax, 2),
        "grand_total": total
    }


# ── Amount in Words ────────────────────────────────────────
def amount_in_words(amount):
    ones = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven",
        "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen",
        "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty",
            "Sixty", "Seventy", "Eighty", "Ninety"]

    def helper(n):
        if n == 0:
            return ""
        elif n < 20:
            return ones[n] + " "
        elif n < 100:
            return tens[n // 10] + " " + helper(n % 10)
        elif n < 1000:
            return ones[n // 100] + " Hundred " + helper(n % 100)
        elif n < 100000:
            return helper(n // 1000) + "Thousand " + helper(n % 1000)
        elif n < 10000000:
            return helper(n // 100000) + "Lakh " + helper(n % 100000)
        else:
            return helper(n // 10000000) + "Crore " + helper(n % 10000000)

    return helper(int(amount)).strip().upper() + " ONLY"


# ── Helpers ────────────────────────────────────────────────
def show_product_list(business, phone):
    bid = business["business_id"]
    products = list(products_col.find({"business_id": bid}))
    items = [f"{p['name']} (HSN: {p['hsn']})" for p in products]
    items.append("Custom Product")
    items.append("Cancel")
    send_options(business, phone, "Select a product:", items)


def show_gst_rates(business, phone):
    send_options(business, phone, "Select GST rate:", ["0%", "5%", "12%", "18%", "28%", "Custom", "Cancel"])


def show_units(business, phone):
    send_options(business, phone, "Select unit:", [
        "KGS", "PCS", "LTR", "MTR", "BOX", "PKT", "Custom", "Cancel"
    ])


def show_summary(business, phone, session):
    totals = calculate_gst(session["products"], session["sale_type"])
    bid = business["business_id"]
    lines = "\n".join([
        f"{i+1}. {p['name']} x{p['qty']} {p['unit']} = Rs.{round(p['rate'] * p['qty'], 2)}"
        for i, p in enumerate(session["products"])
    ])
    if session["sale_type"] == "State Sale":
        tax = f"CGST: Rs.{totals['cgst']}\nSGST: Rs.{totals['sgst']}"
    else:
        tax = f"IGST: Rs.{totals['igst']}"

    summary = (
        f"BILL SUMMARY\n"
        f"--------------------\n"
        f"Invoice #{session['invoice_no']}\n"
        f"Type: {session['sale_type']}\n\n"
        f"Buyer: {session['buyer']['name']}\n"
        f"GSTIN: {session['buyer']['gstin']}\n\n"
        f"{lines}\n\n"
        f"--------------------\n"
        f"Gross:       Rs.{totals['gross']}\n"
        f"{tax}\n"
        f"Grand Total: Rs.{totals['grand_total']}\n"
        f"--------------------\n"
        f"{amount_in_words(totals['grand_total'])}"
    )
    update_session(bid, phone, {"step": "CONFIRM_BILL"})
    send_options(business, phone, summary, ["Generate PDF", "Edit", "Cancel"])


def _send_pdf(business, phone, pdf_path, invoice_no):
    from app.main import send_pdf_whatsapp
    public_url = PUBLIC_URL
    send_pdf_whatsapp(business, phone, pdf_path, invoice_no, public_url)


# ── Re-prompt Helper ───────────────────────────────────────
def _reprompt_for_step(business, phone, step):
    """Send the appropriate prompt for the given step after a cancel-step."""
    bid = business["business_id"]
    if step == "IDLE":
        send_options(business, phone, "Welcome to Billing Bot.", ["New Bill", "Exit"])
    elif step == "ENTER_INVOICE_NO":
        send_message(business, phone, "Enter invoice number (e.g. INV-001):")
    elif step == "ENTER_BUYER_GSTIN":
        send_message(business, phone, "Enter buyer GSTIN:")
    elif step == "ENTER_BUYER_NAME":
        send_message(business, phone, "Enter buyer company name:")
    elif step == "ENTER_BUYER_ADDRESS":
        send_message(business, phone, "Enter buyer address:")
    elif step == "CONFIRM_BUYER":
        session = get_session(bid, phone)
        buyer = session.get("buyer", {})
        send_options(business, phone,
            f"Buyer Details:\nName: {buyer.get('name', 'N/A')}\n"
            f"Address: {buyer.get('address', 'N/A')}\n"
            f"GSTIN: {buyer.get('gstin', 'N/A')}\n\nCorrect?",
            ["Yes", "Edit", "Cancel"])
    elif step == "SELECT_SALE_TYPE":
        send_options(business, phone, "Select sale type:", ["State Sale", "Inter-state", "Cancel"])
    elif step == "SELECT_PRODUCT":
        show_product_list(business, phone)
    elif step == "ENTER_CUSTOM_PRODUCT":
        send_message(business, phone, "Enter product name:")
    elif step == "ENTER_CUSTOM_HSN":
        send_message(business, phone, "Enter HSN code:")
    elif step == "SELECT_GST_RATE":
        show_gst_rates(business, phone)
    elif step == "ENTER_CUSTOM_GST_RATE":
        send_message(business, phone, "Enter custom GST rate (number only, e.g. 3):")
    elif step == "ENTER_RATE":
        send_message(business, phone, "Enter rate per unit:")
    elif step == "SELECT_UNIT":
        show_units(business, phone)
    elif step == "ENTER_CUSTOM_UNIT":
        send_message(business, phone, "Enter custom unit (e.g. BAG, ROLL):")
    elif step == "ENTER_QUANTITY":
        send_message(business, phone, "Enter quantity:")
    elif step == "ADD_MORE_OR_FINISH":
        send_options(business, phone, "Add more products?", ["Add Product", "Generate Bill", "Cancel"])
    elif step == "CONFIRM_BILL":
        session = get_session(bid, phone)
        show_summary(business, phone, session)
    else:
        send_options(business, phone, "Welcome to Billing Bot.", ["New Bill", "Exit"])


# ── Main Handler ───────────────────────────────────────────
def handle_message(business, phone, message):
    bid = business["business_id"]
    session = get_session(bid, phone)
    step = session["step"]
    msg = message.strip()

    # ── CANCEL (all caps) → cancel entire bill, start over ──
    if msg == "CANCEL":
        reset_session(bid, phone)
        send_options(business, phone,
            "🚫 Bill cancelled. Everything has been reset.\n\nStart a new bill?",
            ["New Bill", "Exit"])
        return

    # ── "cancel step" (case-insensitive) → undo previous step ──
    if msg.lower() == "cancel step":
        new_step, success = go_back_one_step(bid, phone)
        if success:
            send_message(business, phone, f"↩️ Step cancelled. Going back...")
            _reprompt_for_step(business, phone, new_step)
        else:
            send_message(business, phone, "ℹ️ Nothing to cancel — you're at the start.")
            send_options(business, phone, "Welcome to Billing Bot.", ["New Bill", "Exit"])
        return

    # ── Legacy cancel ("0" or "cancel" lowercase) for menu options ──
    if msg == "0" or msg.lower() == "cancel":
        reset_session(bid, phone)
        send_options(business, phone, "Bill cancelled. Start a new one?", ["New Bill", "Exit"])
        return

    # IDLE
    if step == "IDLE":
        if msg == "1":
            update_session(bid, phone, {"step": "ENTER_INVOICE_NO"})
            send_message(business, phone, "Enter invoice number (e.g. INV-001):")
        else:
            send_options(business, phone, "Welcome to Billing Bot.", ["New Bill", "Exit"])

    # ENTER INVOICE NUMBER (manual)
    elif step == "ENTER_INVOICE_NO":
        invoice_no = msg.strip()
        if not invoice_no:
            send_message(business, phone, "Invoice number cannot be empty. Please enter again:")
            return
        update_session(bid, phone, {"step": "ENTER_BUYER_GSTIN", "invoice_no": invoice_no})
        send_message(business, phone, f"Invoice #{invoice_no} set.\n\nEnter buyer GSTIN:")

    # ENTER BUYER GSTIN
    elif step == "ENTER_BUYER_GSTIN":
        gstin = msg.upper().strip()
        buyer = {"gstin": gstin, "state_code": gstin[:2]}

        # Try auto-fetch from GST portal
        send_message(business, phone, "🔍 Looking up GSTIN...")
        gst_info = fetch_gst_details(gstin)

        if gst_info["found"]:
            buyer["name"] = gst_info["name"]
            buyer["address"] = gst_info["address"]
            update_session(bid, phone, {"buyer": buyer, "step": "CONFIRM_BUYER"})

            # Let the user know if this was a cached lookup (saved API credit)
            if gst_info.get("cached"):
                header = "💾 GST Details (from saved records)"
            else:
                header = "✅ GST Details Found!"

            send_options(business, phone,
                f"{header}\n\n"
                f"Name: {buyer['name']}\n"
                f"Address: {buyer['address']}\n"
                f"GSTIN: {buyer['gstin']}\n"
                f"Status: {gst_info['status']}\n\n"
                f"Is this correct?",
                ["Yes", "Edit", "Cancel"]
            )
        else:
            update_session(bid, phone, {"buyer": buyer, "step": "GST_LOOKUP_FAILED"})
            send_options(business, phone,
                "⚠️ Could not fetch details for this GSTIN.\n\nWhat would you like to do?",
                ["Enter Manually", "Retry GSTIN", "Cancel"]
            )

    # GST LOOKUP FAILED
    elif step == "GST_LOOKUP_FAILED":
        if msg == "1":
            update_session(bid, phone, {"step": "ENTER_BUYER_NAME"})
            send_message(business, phone, "Enter buyer company name:")
        elif msg == "2":
            update_session(bid, phone, {"step": "ENTER_BUYER_GSTIN"})
            send_message(business, phone, "Enter buyer GSTIN:")
        elif msg == "3":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            send_options(business, phone, "Please select a valid option.", ["Enter Manually", "Retry GSTIN", "Cancel"])

    # ENTER BUYER NAME
    elif step == "ENTER_BUYER_NAME":
        buyer = session["buyer"]
        buyer["name"] = msg
        update_session(bid, phone, {"buyer": buyer, "step": "ENTER_BUYER_ADDRESS"})
        send_message(business, phone, "Enter buyer address:")

    # ENTER BUYER ADDRESS
    elif step == "ENTER_BUYER_ADDRESS":
        buyer = session["buyer"]
        buyer["address"] = msg
        update_session(bid, phone, {"buyer": buyer, "step": "CONFIRM_BUYER"})
        send_options(business, phone,
            f"Buyer Details:\nName: {buyer['name']}\nAddress: {buyer['address']}\nGSTIN: {buyer['gstin']}\n\nCorrect?",
            ["Yes", "Edit", "Cancel"]
        )

    # CONFIRM BUYER
    elif step == "CONFIRM_BUYER":
        if msg == "1":
            update_session(bid, phone, {"step": "SELECT_SALE_TYPE"})
            send_options(business, phone, "Select sale type:", ["State Sale", "Inter-state", "Cancel"])
        elif msg == "2":
            update_session(bid, phone, {"step": "ENTER_BUYER_GSTIN"})
            send_message(business, phone, "Enter buyer GSTIN again:")
        elif msg == "3":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            send_options(business, phone, "Please select a valid option.", ["Yes", "Edit", "Cancel"])

    # SELECT SALE TYPE
    elif step == "SELECT_SALE_TYPE":
        if msg == "1":
            update_session(bid, phone, {"sale_type": "State Sale", "step": "SELECT_PRODUCT"})
            show_product_list(business, phone)
        elif msg == "2":
            update_session(bid, phone, {"sale_type": "Inter-state", "step": "SELECT_PRODUCT"})
            show_product_list(business, phone)
        elif msg == "3":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            send_options(business, phone, "Select sale type:", ["State Sale", "Inter-state", "Cancel"])

    # SELECT PRODUCT
    elif step == "SELECT_PRODUCT":
        products = list(products_col.find({"business_id": bid}))
        total = len(products)
        if msg == str(total + 1):
            update_session(bid, phone, {"step": "ENTER_CUSTOM_PRODUCT"})
            send_message(business, phone, "Enter product name:")
        elif msg == str(total + 2):
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        elif msg.isdigit() and 1 <= int(msg) <= total:
            p = products[int(msg) - 1]
            update_session(bid, phone, {
                "current_product": {
                    "name": p["name"],
                    "hsn": p["hsn"],
                    "gst_rate": p["gst_rate"]
                },
                "step": "ENTER_RATE"
            })
            send_message(business, phone, f"{p['name']} selected.\n\nEnter rate per unit:")
        else:
            show_product_list(business, phone)

    # CUSTOM PRODUCT NAME
    elif step == "ENTER_CUSTOM_PRODUCT":
        update_session(bid, phone, {
            "current_product": {"name": msg},
            "step": "ENTER_CUSTOM_HSN"
        })
        send_message(business, phone, "Enter HSN code:")

    # CUSTOM HSN
    elif step == "ENTER_CUSTOM_HSN":
        cp = session["current_product"]
        cp["hsn"] = msg
        update_session(bid, phone, {"current_product": cp, "step": "SELECT_GST_RATE"})
        show_gst_rates(business, phone)

    # SELECT GST RATE
    elif step == "SELECT_GST_RATE":
        rates = [0, 5, 12, 18, 28]
        if msg.isdigit() and 1 <= int(msg) <= len(rates):
            cp = session["current_product"]
            cp["gst_rate"] = rates[int(msg) - 1]
            update_session(bid, phone, {"current_product": cp, "step": "ENTER_RATE"})
            send_message(business, phone, f"GST {rates[int(msg)-1]}% selected.\n\nEnter rate per unit:")
        elif msg == "6":
            update_session(bid, phone, {"step": "ENTER_CUSTOM_GST_RATE"})
            send_message(business, phone, "Enter custom GST rate (number only, e.g. 3):")
        elif msg == "7":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            show_gst_rates(business, phone)

    # CUSTOM GST RATE
    elif step == "ENTER_CUSTOM_GST_RATE":
        try:
            cp = session["current_product"]
            cp["gst_rate"] = float(msg)
            update_session(bid, phone, {"current_product": cp, "step": "ENTER_RATE"})
            send_message(business, phone, f"GST {msg}% saved.\n\nEnter rate per unit:")
        except Exception:
            send_message(business, phone, "Invalid. Enter number only (e.g. 3):")

    # ENTER RATE
    elif step == "ENTER_RATE":
        try:
            cp = session["current_product"]
            cp["rate"] = float(msg)
            update_session(bid, phone, {"current_product": cp, "step": "SELECT_UNIT"})
            show_units(business, phone)
        except Exception:
            send_message(business, phone, "Invalid. Enter number only (e.g. 49):")

    # SELECT UNIT
    elif step == "SELECT_UNIT":
        units = ["KGS", "PCS", "LTR", "MTR", "BOX", "PKT"]
        if msg.isdigit() and 1 <= int(msg) <= len(units):
            cp = session["current_product"]
            cp["unit"] = units[int(msg) - 1]
            update_session(bid, phone, {"current_product": cp, "step": "ENTER_QUANTITY"})
            send_message(business, phone, f"Unit: {units[int(msg)-1]}\n\nEnter quantity:")
        elif msg == "7":
            update_session(bid, phone, {"step": "ENTER_CUSTOM_UNIT"})
            send_message(business, phone, "Enter custom unit (e.g. BAG, ROLL):")
        elif msg == "8":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            show_units(business, phone)

    # CUSTOM UNIT
    elif step == "ENTER_CUSTOM_UNIT":
        cp = session["current_product"]
        cp["unit"] = msg.upper()
        update_session(bid, phone, {"current_product": cp, "step": "ENTER_QUANTITY"})
        send_message(business, phone, f"Unit: {msg.upper()}\n\nEnter quantity:")

    # ENTER QUANTITY
    elif step == "ENTER_QUANTITY":
        try:
            qty = float(msg)
            cp = session["current_product"]
            cp["qty"] = qty
            products = session["products"]
            products.append(cp)
            gross = round(cp["rate"] * qty, 2)
            update_session(bid, phone, {
                "products": products,
                "current_product": {},
                "step": "ADD_MORE_OR_FINISH"
            })
            send_options(business, phone,
                f"Added.\n{cp['name']} x{qty} {cp['unit']} = Rs.{gross}\n\nAdd more products?",
                ["Add Product", "Generate Bill", "Cancel"]
            )
        except Exception:
            send_message(business, phone, "Invalid. Enter number only:")

    # ADD MORE OR FINISH
    elif step == "ADD_MORE_OR_FINISH":
        if msg == "1":
            update_session(bid, phone, {"step": "SELECT_PRODUCT"})
            show_product_list(business, phone)
        elif msg == "2":
            show_summary(business, phone, session)
        elif msg == "3":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            send_options(business, phone, "Please select:", ["Add Product", "Generate Bill", "Cancel"])

    # CONFIRM BILL
    elif step == "CONFIRM_BILL":
        if msg == "1":
            from app.pdf_generator import generate_pdf
            from app.database import invoices_col
            from datetime import datetime
            session = get_session(bid, phone)
            totals = calculate_gst(session["products"], session["sale_type"])
            pdf_path = generate_pdf(session, business, totals)
            invoices_col.insert_one({
                "business_id": bid,
                "invoice_no": session["invoice_no"],
                "buyer": session["buyer"],
                "products": session["products"],
                "totals": totals,
                "sale_type": session["sale_type"],
                "date": datetime.now()
            })
            _send_pdf(business, phone, pdf_path, session["invoice_no"])
            reset_session(bid, phone)
        elif msg == "2":
            update_session(bid, phone, {"step": "SELECT_PRODUCT"})
            show_product_list(business, phone)
        elif msg == "3":
            reset_session(bid, phone)
            send_message(business, phone, "Bill cancelled.")
        else:
            send_options(business, phone, "Please select:", ["Generate PDF", "Edit", "Cancel"])