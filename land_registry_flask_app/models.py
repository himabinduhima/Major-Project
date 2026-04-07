from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# Example Land Registry Table
class LandRecord(db.Model):
    __tablename__ = 'land_records'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    owner_name = db.Column(db.String(100), nullable=False)
    property_location = db.Column(db.String(200), nullable=False)
    property_size = db.Column(db.Float, nullable=False)
    market_value = db.Column(db.Float, nullable=False)
    registration_date = db.Column(db.String(50), nullable=False)
