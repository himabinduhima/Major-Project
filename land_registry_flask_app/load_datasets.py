import pandas as pd
from pymongo import MongoClient
from pathlib import Path

# Folder with CSV files
FOLDER = Path(r"C:\Users\krishna sree\OneDrive\Desktop\Datasets_Land")

FILES = {
    "users.csv": "users",
    "lands.csv": "lands",
    "tokens.csv": "tokens",
    "fraud_reports.csv": "fraud_reports",
}

DB_NAME = "land_registry"
RESET_COLLECTIONS = False  # set True if you want to clear old collections first


def load_csv_to_mongo(file_path, collection):
    df = pd.read_csv(file_path)
    records = df.to_dict(orient="records")

    if RESET_COLLECTIONS:
        collection.drop()

    if records:
        collection.insert_many(records)
        print(f"✅ Inserted {len(records):,} into '{collection.name}'")
    else:
        print(f"⚠️ No data in {file_path}")


def main():
    client = MongoClient("mongodb://localhost:27017/")
    db = client[DB_NAME]

    print("📂 CSV files found:", [p.name for p in FOLDER.iterdir() if p.suffix == ".csv"])

    for filename, coll_name in FILES.items():
        file_path = FOLDER / filename
        if file_path.exists():
            load_csv_to_mongo(file_path, db[coll_name])
        else:
            print(f"❌ Missing file: {filename}")

    # Show counts
    for _, coll_name in FILES.items():
        print(f"📊 {coll_name} count:", db[coll_name].count_documents({}))

    print("🎉 All CSVs inserted successfully!")


if __name__ == "__main__":
    main()
