import pandas as pd
from app import app, db, LandRecord

# Load dataset
df = pd.read_csv("land_data.csv")  # Replace with your dataset filename

with app.app_context():
    for _, row in df.iterrows():
        record = LandRecord(
            owner_name=row["OwnerName"],               # adjust column names
            property_location=row["PropertyLocation"],
            property_size=row["PropertySize"],
            market_value=row["MarketValue"],
            registration_date=row["RegistrationDate"]
        )
        db.session.add(record)

    db.session.commit()
    print("✅ Dataset loaded into database successfully!")
