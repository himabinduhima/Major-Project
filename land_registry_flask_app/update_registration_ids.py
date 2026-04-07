from pymongo import MongoClient
import uuid

# Connect to MongoDB (change DB name if yours is different)
client = MongoClient("mongodb://localhost:27017/")
db = client["land_registry_db"]   # <-- use your DB name
lands_col = db["lands"]

# Add registration_id to lands that don’t have one
for land in lands_col.find({"registration_id": {"$exists": False}}):
    reg_id = "REG-" + str(uuid.uuid4())[:8].upper()
    lands_col.update_one(
        {"_id": land["_id"]},
        {"$set": {"registration_id": reg_id}}
    )
    print(f"✅ Updated Land ID {land['_id']} with Registration ID {reg_id}")

print("🎉 Done! All missing registration IDs have been updated.")
