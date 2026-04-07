import random
from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["land_registry"]
lands = db["lands"]

# Update lands where price is missing (None, empty string, or 0)
for land in lands.find({"$or": [{"price": None}, {"price": ""}, {"price": 0}]}):
    # Generate random price between 2 lakh and 3 crore
    new_price = random.randint(200000, 30000000)

    lands.update_one(
        {"_id": land["_id"]},
        {"$set": {"price": new_price}}
    )
    print("Updated:", land["_id"], "→ ₹", new_price)