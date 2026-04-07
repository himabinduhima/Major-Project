from pathlib import Path
import pandas as pd
from pymongo import MongoClient

# Folder where your files are
DATA_DIR = Path(r"C:\Users\krishna sree\OneDrive\Desktop\Datasets_Land")

# Map actual filenames -> Mongo collection
FILES = {
    "users.csv.xls": "users",
    "lands.csv.xls": "lands",
    "tokens.csv.xls": "tokens",
    "fraud_reports.csv.xls": "fraud_reports",
}


DB_NAME = "land_registry"
MONGO_URI = "mongodb://localhost:27017/"
RESET_COLLECTIONS = False   # True = clear collection before inserting

def read_file(path: Path) -> pd.DataFrame:
    """Try reading as Excel first, fallback to CSV if needed."""
    try:
        return pd.read_excel(path, engine="xlrd")
    except Exception:
        try:
            return pd.read_excel(path, engine="openpyxl")
        except Exception:
            print(f"⚠️ '{path.name}' is not real Excel, trying CSV reader")
            return pd.read_csv(path)

def clean_df(df: pd.DataFrame) -> pd.DataFrame:
    return df.where(pd.notnull(df), None)

def load_file(db, filename: str, collection_name: str):
    path = DATA_DIR / filename
    if not path.exists():
        print(f"❌ File not found: {path}")
        return

    df = clean_df(read_file(path))
    if df.empty:
        print(f"⚠️ No rows in {filename}")
        return

    # Save a clean .csv copy
    csv_path = DATA_DIR / f"{collection_name}.csv"
    df.to_csv(csv_path, index=False)
    print(f"  → Saved clean CSV: {csv_path}")

    records = df.to_dict(orient="records")
    if RESET_COLLECTIONS:
        db[collection_name].drop()

    db[collection_name].insert_many(records)
    print(f"✅ Inserted {len(records)} rows into '{collection_name}'")

def main():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]

    print("📂 Folder contains:", [p.name for p in DATA_DIR.iterdir() if p.is_file()])

    for filename, coll in FILES.items():
        load_file(db, filename, coll)

    print("\n📊 Final counts:")
    for coll in FILES.values():
        print(f"  {coll}: {db[coll].count_documents({})}")

if __name__ == "__main__":
    main()
