from pymongo import MongoClient
from app.config import MONGO_URI

client = MongoClient(MONGO_URI)
db = client["billing"]

# Collections
businesses_col = db["businesses"]
products_col = db["products"]
sessions_col = db["sessions"]
invoices_col = db["invoices"]
gstin_cache_col = db["gstin_cache"]