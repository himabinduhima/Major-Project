import pandas as pd
from pymongo import MongoClient

# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")
db = client["land_registry"]
lands = db.lands

# Load dataset (place lands_dataset.csv in same folder)
df = pd.read_csv("lands_dataset.csv")

# Normalize column names (to lowercase for consistency)
df.columns = [col.strip().lower() for col in df.columns]

# Example expected columns: owner, location, price, phone, registration_id
for _, row in df.iterrows():
    lands.update_one(
        {"registration_id": row["registration_id"]},  # Match existing record
        {"$set": {
            "name": row.get("owner", "Not specified"),       # Update Owner -> name
            "price": row.get("price", "Not specified"),
            "phone": row.get("phone", "Not specified"),
            "location": row.get("location", "Not specified"),
            "status": row.get("status", "Not specified")
        }}
    )

print("✅ Migration completed! Database updated with real dataset values.")