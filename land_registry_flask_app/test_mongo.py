from pymongo import MongoClient

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "land_registry"

print("Starting MongoDB connection test...")

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
    client.server_info()  # force connection check
    db = client[DB_NAME]
    print("Connected to MongoDB ✅")
    print("Database:", DB_NAME)
    print("Collections:", db.list_collection_names())
except Exception as e:
    print("Cannot connect to MongoDB ❌:", e)
