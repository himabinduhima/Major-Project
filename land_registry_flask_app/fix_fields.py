from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")
db = client["land_registry"]
lands = db["lands"]

# Migrate "value" → "price"
for doc in lands.find({"value": {"$exists": True}}):
    lands.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {"price": doc["value"]},
            "$unset": {"value": ""}
        }
    )

print("Migration done ✅. All 'value' fields converted to 'price'.")
