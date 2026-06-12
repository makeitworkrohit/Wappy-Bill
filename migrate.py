"""
One-time migration script: Single-tenant → Multi-tenant

Converts existing data to multi-tenant format:
1. Takes existing seller document → creates business document
2. Adds business_id to all existing products, sessions, invoices
3. Creates MongoDB indexes for efficient multi-tenant queries

Usage:
    python migrate.py
"""

from pymongo import MongoClient
from dotenv import load_dotenv
from datetime import datetime
import os

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI"))
db = client["billing"]

# ── Set your business_id here (must match DEFAULT_BUSINESS_ID in .env) ──
BUSINESS_ID = os.getenv("DEFAULT_BUSINESS_ID", "your_business_id")


def migrate():
    print("=" * 60)
    print("  MULTI-TENANT MIGRATION")
    print("=" * 60)

    # ── Step 1: Create business document from seller ──────
    print("\n[1/5] Creating business document...")

    existing_business = db.businesses.find_one({"business_id": BUSINESS_ID})
    if existing_business:
        print(f"  ⚠️  Business '{BUSINESS_ID}' already exists. Skipping creation.")
    else:
        seller = db.seller.find_one({})
        if seller:
            business = {
                "business_id": BUSINESS_ID,
                "name": seller.get("name", "YOUR_BUSINESS_NAME"),
                "gstin": seller.get("gstin", ""),
                "address": seller.get("address", ""),
                "email": seller.get("email", ""),
                "mobile": seller.get("mobile", ""),
                "logo_path": seller.get("logo_path", ""),
                "terms": seller.get("terms", ""),
                "phone_number_id": "",      # Will be set when moving to Meta
                "whatsapp_token": "",        # Will be set when moving to Meta
                "plan": "starter",
                "invoice_prefix": "SLT",
                "invoice_counter": 0,       # Next invoice will be SLT-001
                "active": True,
                "created_at": datetime.now()
            }
        else:
            print("  ⚠️  No seller document found. Creating default business.")
            business = {
                "business_id": BUSINESS_ID,
                "name": "YOUR_BUSINESS_NAME",
                "gstin": "YOUR_GSTIN_HERE",
                "address": "",
                "email": "",
                "mobile": "",
                "logo_path": "",
                "terms": "",
                "phone_number_id": "",
                "whatsapp_token": "",
                "plan": "starter",
                "invoice_prefix": "INV",
                "invoice_counter": 0,
                "active": True,
                "created_at": datetime.now()
            }

        db.businesses.insert_one(business)
        print(f"  ✅ Business '{BUSINESS_ID}' created")

    # ── Step 2: Add business_id to products ───────────────
    print("\n[2/5] Migrating products...")
    result = db.products.update_many(
        {"business_id": {"$exists": False}},
        {"$set": {"business_id": BUSINESS_ID}}
    )
    print(f"  ✅ {result.modified_count} products updated")

    # ── Step 3: Add business_id to sessions ───────────────
    print("\n[3/5] Migrating sessions...")
    result = db.sessions.update_many(
        {"business_id": {"$exists": False}},
        {"$set": {"business_id": BUSINESS_ID}}
    )
    print(f"  ✅ {result.modified_count} sessions updated")

    # ── Step 4: Add business_id to invoices ───────────────
    print("\n[4/5] Migrating invoices...")
    result = db.invoices.update_many(
        {"business_id": {"$exists": False}},
        {"$set": {"business_id": BUSINESS_ID}}
    )
    print(f"  ✅ {result.modified_count} invoices updated")

    # ── Step 5: Create indexes ────────────────────────────
    print("\n[5/5] Creating indexes...")
    db.sessions.create_index([("business_id", 1), ("phone", 1)], unique=True)
    db.products.create_index([("business_id", 1)])
    db.invoices.create_index([("business_id", 1)])
    db.businesses.create_index([("business_id", 1)], unique=True)
    db.businesses.create_index([("phone_number_id", 1)])
    print("  ✅ Indexes created")

    # ── Summary ───────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  MIGRATION COMPLETE")
    print("=" * 60)
    print(f"\n  Business ID:      {BUSINESS_ID}")
    print(f"  Products:         {db.products.count_documents({'business_id': BUSINESS_ID})}")
    print(f"  Sessions:         {db.sessions.count_documents({'business_id': BUSINESS_ID})}")
    print(f"  Invoices:         {db.invoices.count_documents({'business_id': BUSINESS_ID})}")
    print(f"\n  Next steps:")
    print(f"  1. Set DEFAULT_BUSINESS_ID={BUSINESS_ID} in .env")
    print(f"  2. Restart the server")
    print(f"  3. Test the bot via WhatsApp\n")


if __name__ == "__main__":
    migrate()
