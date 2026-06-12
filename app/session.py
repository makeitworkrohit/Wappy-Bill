from app.database import sessions_col
from datetime import datetime

# All possible steps in the billing flow
STEPS = [
    "IDLE",
    "ENTER_INVOICE_NO",
    "ENTER_BUYER_GSTIN",
    "GST_LOOKUP_FAILED",
    "ENTER_BUYER_NAME",
    "ENTER_BUYER_ADDRESS",
    "CONFIRM_BUYER",
    "SELECT_SALE_TYPE",
    "SELECT_PRODUCT",
    "ENTER_CUSTOM_PRODUCT",
    "ENTER_CUSTOM_HSN",
    "SELECT_GST_RATE",
    "ENTER_CUSTOM_GST_RATE",
    "ENTER_RATE",
    "SELECT_UNIT",
    "ENTER_CUSTOM_UNIT",
    "ENTER_QUANTITY",
    "ADD_MORE_OR_FINISH",
    "CONFIRM_BILL",
    "BILL_GENERATED"
]


def get_session(business_id, phone):
    """Get or create a session for a specific business + phone combination."""
    session = sessions_col.find_one({"business_id": business_id, "phone": phone})
    if not session:
        session = {
            "business_id": business_id,
            "phone": phone,
            "step": "IDLE",
            "invoice_no": None,
            "buyer": {},
            "sale_type": None,
            "products": [],
            "current_product": {},
            "created_at": datetime.now()
        }
        sessions_col.insert_one(session)
    return session


def update_session(business_id, phone, data):
    """Update session fields for a specific business + phone."""
    sessions_col.update_one(
        {"business_id": business_id, "phone": phone},
        {"$set": data}
    )


def reset_session(business_id, phone):
    """Reset session to IDLE state for a specific business + phone."""
    sessions_col.update_one(
        {"business_id": business_id, "phone": phone},
        {"$set": {
            "step": "IDLE",
            "invoice_no": None,
            "buyer": {},
            "sale_type": None,
            "products": [],
            "current_product": {},
        }}
    )