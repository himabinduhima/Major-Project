from pymongo import MongoClient
import random

# connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")
db = client["land_registry"]

# iterate over users and update phone numbers
for user in db.users.find():
    # generate random 10-digit phone number starting with 9,8,7,6
    phone = str(random.choice([9, 8, 7, 6])) + "".join([str(random.randint(0, 9)) for _ in range(9)])
    
    db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"phone": phone}}
    )
    print(f"Updated {user['name']} -> {phone}")

print("✅ Phone numbers updated successfully!")