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


# Maps each step → (previous_step, fields_to_clear)
# "fields_to_clear" is a dict of session keys to reset when going back.
# Use None as the value to leave a field untouched.
STEP_BACK_MAP = {
    "ENTER_INVOICE_NO":     ("IDLE",                {}),
    "ENTER_BUYER_GSTIN":    ("ENTER_INVOICE_NO",    {"invoice_no": None}),
    "GST_LOOKUP_FAILED":    ("ENTER_BUYER_GSTIN",   {"buyer": {}}),
    "ENTER_BUYER_NAME":     ("ENTER_BUYER_GSTIN",   {"buyer": {}}),
    "ENTER_BUYER_ADDRESS":  ("ENTER_BUYER_NAME",    {}),  # keep buyer.name
    "CONFIRM_BUYER":        ("ENTER_BUYER_GSTIN",   {"buyer": {}}),
    "SELECT_SALE_TYPE":     ("CONFIRM_BUYER",       {}),
    "SELECT_PRODUCT":       ("SELECT_SALE_TYPE",    {"sale_type": None}),
    "ENTER_CUSTOM_PRODUCT": ("SELECT_PRODUCT",      {"current_product": {}}),
    "ENTER_CUSTOM_HSN":     ("ENTER_CUSTOM_PRODUCT",{"current_product": {}}),
    "SELECT_GST_RATE":      ("ENTER_CUSTOM_HSN",    {}),  # keep product name+hsn
    "ENTER_CUSTOM_GST_RATE":("SELECT_GST_RATE",     {}),
    "ENTER_RATE":           ("SELECT_PRODUCT",      {"current_product": {}}),
    "SELECT_UNIT":          ("ENTER_RATE",          {}),
    "ENTER_CUSTOM_UNIT":    ("SELECT_UNIT",         {}),
    "ENTER_QUANTITY":       ("SELECT_UNIT",         {}),
    "ADD_MORE_OR_FINISH":   ("SELECT_PRODUCT",      {}),  # special: also pop last product
    "CONFIRM_BILL":         ("ADD_MORE_OR_FINISH",  {}),
}


def go_back_one_step(business_id, phone):
    """Go back one step in the billing flow.
    Returns (new_step, success).  success=False if already at IDLE.
    """
    session = get_session(business_id, phone)
    current = session["step"]

    if current == "IDLE":
        return ("IDLE", False)

    if current not in STEP_BACK_MAP:
        # Unknown step → just go to IDLE
        reset_session(business_id, phone)
        return ("IDLE", False)

    prev_step, fields_to_clear = STEP_BACK_MAP[current]
    update_data = {"step": prev_step}
    update_data.update(fields_to_clear)

    # Special case: if we're leaving ADD_MORE_OR_FINISH, remove the last
    # product that was just added (undo the add).
    if current == "ADD_MORE_OR_FINISH":
        products = list(session.get("products", []))
        if products:
            products.pop()
        update_data["products"] = products
        update_data["current_product"] = {}

    update_session(business_id, phone, update_data)
    return (prev_step, True)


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