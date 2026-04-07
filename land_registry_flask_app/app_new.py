# app_new.py
import os
import json
import random
import string
from pathlib import Path
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, jsonify, session, send_from_directory
)
from pymongo import MongoClient
from bson.objectid import ObjectId
from dotenv import load_dotenv
from datetime import datetime
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

# optional web3 (prepared for future)
try:
    from web3 import Web3
except Exception:
    Web3 = None

load_dotenv()

# ---------- CONFIG ----------
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "land_registry")
DEPLOYED_JSON = os.getenv("DEPLOYED_JSON", "deployed_contract.json")
FLASK_SECRET = os.getenv("FLASK_SECRET", "dev-secret-key")
UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "static/uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------- DATABASE ----------
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
users_col = db["users"]
lands_col = db["lands"]
tokens_col = db["tokens"]
fraud_col = db["fraud_reports"]

# ---------- Web3 (optional) ----------
w3 = None
contract = None
if Web3:
    w3 = Web3(Web3.HTTPProvider(os.getenv("WEB3_PROVIDER", "http://127.0.0.1:8545")))
    if Path(DEPLOYED_JSON).exists():
        try:
            data = json.loads(Path(DEPLOYED_JSON).read_text())
            contract = w3.eth.contract(
                address=Web3.to_checksum_address(data["address"]), abi=data["abi"]
            )
        except Exception as e:
            print("Could not load deployed_contract.json:", e)

# ---------- Flask ----------
app = Flask(__name__)
app.secret_key = FLASK_SECRET
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

@app.context_processor
def inject_datetime():
    return {"datetime": datetime}

# ---------- HELPERS ----------
def ensure_admin_user():
    """Create default admin if missing."""
    admin = users_col.find_one({"username": "admin"})
    if not admin:
        users_col.insert_one({
            "username": "admin",
            "password": generate_password_hash("admin123"),
            "role": "admin",
            "created_at": datetime.utcnow()
        })
        print("Admin user created: username=admin password=admin123")

ensure_admin_user()

def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "user_oid" not in session and "user_id" not in session:
            flash("Please login to continue", "warning")
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper

def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        user = None
        if session.get("user_oid"):
            try:
                user = users_col.find_one({"_id": ObjectId(session["user_oid"])})
            except Exception:
                user = None
        if not user and session.get("user_id"):
            user = users_col.find_one({"user_id": session.get("user_id")})
        if not user or user.get("role") != "admin":
            flash("Admin privilege required", "danger")
            return redirect(url_for("home"))
        return f(*a, **kw)
    return wrapper

def convert_doc(doc):
    """Prepare land doc for templates (safe access and defaults)."""
    if not doc:
        return doc
    try:
        doc["_id"] = str(doc["_id"])
    except Exception:
        doc["_id"] = doc.get("_id", "N/A")
    doc["name"] = doc.get("name") or doc.get("land_name") or doc.get("owner") or f"Land-{doc.get('registration_id','N/A')}"
    doc["price"] = doc.get("price") if doc.get("price") not in (None, "", 0, 0.0) else "Not specified"
    doc["location"] = doc.get("location") or "Not specified"
    doc["phone"] = doc.get("phone") or doc.get("phone_number") or "Not specified"
    doc["registration_id"] = doc.get("registration_id") or "N/A"
    doc["owner_name"] = doc.get("owner_name") or doc.get("owner") or "Not specified"
    return doc

def generate_registration_id():
    return "REG-" + ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))

def _aggregate_lands_with_users(limit=None):
    pipeline = [
        {
            "$lookup": {
                "from": "users",
                "let": {"land_user_id": "$user_id"},
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$or": [
                                    {"$and": [{"$ne": ["$user_id", None]}, {"$eq": ["$user_id", "$$land_user_id"]}]},
                                    {"$and": [{"$ne": ["$_id", None]}, {"$eq": [{"$toString": "$_id"}, {"$toString": "$$land_user_id"}]}]}
                                ]
                            }
                        }
                    }
                ],
                "as": "user_details"
            }
        },
        {"$unwind": {"path": "$user_details", "preserveNullAndEmptyArrays": True}},
        {"$sort": {"_id": -1}},
        {
            "$project": {
                "_id": 1,
                "registration_id": 1,
                "name": {"$ifNull": ["$name", "$user_details.name"]},
                "owner_name": {"$ifNull": ["$owner", "$user_details.name"]},
                "phone": {"$ifNull": ["$phone", "$user_details.phone"]},
                "price": 1,
                "location": 1,
                "description": 1,
                "user_id": 1,
                "created_at": 1
            }
        }
    ]
    if limit:
        pipeline.insert(0, {"$limit": int(limit)})
    results = list(lands_col.aggregate(pipeline))
    return [convert_doc(d) for d in results]

# ---------- AUTH ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Please enter both username and password", "warning")
            return redirect(url_for("login"))

        user = users_col.find_one({"username": username})
        if not user or not check_password_hash(user.get("password", ""), password):
            flash("Invalid username or password", "danger")
            return redirect(url_for("login"))

        session["user_oid"] = str(user["_id"])
        session["user_id"] = user.get("user_id") if user.get("user_id") else session["user_oid"]
        session["username"] = user.get("username")
        session["role"] = user.get("role", "user")
        flash(f"Welcome {session['username']}!", "success")
        return redirect(url_for("home"))
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Please fill required fields", "warning")
            return redirect(url_for("register"))
        if users_col.find_one({"username": username}):
            flash("Username already exists", "warning")
            return redirect(url_for("register"))
        users_col.insert_one({
            "username": username,
            "password": generate_password_hash(password),
            "role": "user",
            "created_at": datetime.utcnow()
        })
        flash("Registration successful — please login", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out", "success")
    return redirect(url_for("login"))

# ---------- PAGES ----------
@app.route("/")
@login_required
def home():
    return render_template("home.html")

# ---------- LANDS CRUD ----------
@app.route("/lands")
@login_required
def show_lands():
    lands = _aggregate_lands_with_users()
    return render_template("lands.html", lands=lands)

@app.route("/land/<land_id>")
@login_required
def view_land(land_id):
    try:
        doc = lands_col.find_one({"_id": ObjectId(land_id)})
    except Exception:
        doc = None
    if not doc:
        flash("Land not found", "warning")
        return redirect(url_for("show_lands"))
    user = None
    if doc.get("user_id"):
        try:
            if isinstance(doc["user_id"], str) and ObjectId.is_valid(doc["user_id"]):
                user = users_col.find_one({"_id": ObjectId(doc["user_id"])})
            else:
                user = users_col.find_one({"user_id": doc["user_id"]})
        except Exception:
            user = None
    doc = convert_doc(doc)
    return render_template("view_land.html", land=doc, user=user)

@app.route("/add_land", methods=["GET", "POST"])
@login_required
def add_land():
    if request.method == "POST":
        name = request.form.get("name")
        price = request.form.get("price")
        location = request.form.get("location")
        phone = request.form.get("phone")
        description = request.form.get("description")

        price = request.form.get("price")
        try:
            price_value = float(price) if price else random.choice([200000, 500000, 1000000, 1200000, 750000])
        except ValueError:
            price_value = random.choice([200000, 500000, 1000000, 1200000, 750000])

        reg_id = generate_registration_id()

        land_doc = {
            "name": name,
            "price": price_value,
            "location": location,
            "phone": phone,
            "description": description,
            "registration_id": reg_id,
            "user_id": session["user_id"],
            "owner_name": session["username"],
            "created_at": datetime.utcnow()
        }

        lands_col.insert_one(land_doc)
        flash("✅ Land added successfully!", "success")
        return redirect(url_for("show_lands"))

    return render_template("add_land.html")

@app.route("/edit_land/<land_id>", methods=["GET", "POST"])
@login_required
def edit_land(land_id):
    land = lands_col.find_one({"_id": ObjectId(land_id)})
    if not land:
        flash("Land not found.", "danger")
        return redirect(url_for("show_lands"))

    if str(land.get("user_id")) != str(session["user_id"]):
        flash("You are not authorized to edit this land", "danger")
        return redirect(url_for("my_lands"))

    if request.method == "POST":
        name = request.form.get("name")
        price = request.form.get("price")
        location = request.form.get("location")
        phone = request.form.get("phone")
        description = request.form.get("description")

        price = request.form.get("price")
        try:
            price_value = float(price) if price else random.choice([200000, 500000, 1000000, 1200000, 750000])
        except ValueError:
            price_value = random.choice([200000, 500000, 1000000, 1200000, 750000])

        lands_col.update_one(
            {"_id": ObjectId(land_id)},
            {"$set": {
                "name": name,
                "price": price_value,
                "location": location,
                "phone": phone,
                "description": description
            }}
        )
        flash("✅ Land updated successfully!", "success")
        return redirect(url_for("view_land", land_id=land_id))

    return render_template("edit_land.html", land=land)

@app.route("/lands/delete/<land_id>", methods=["POST"])
@login_required
def delete_land(land_id):
    try:
        land = lands_col.find_one({"_id": ObjectId(land_id)})
    except Exception:
        land = None
    if not land:
        flash("Land not found", "warning")
        return redirect(url_for("show_lands"))
    if session.get("role") != "admin" and str(land.get("user_id")) != str(session.get("user_id")):
        flash("You are not authorized to delete this land", "danger")
        return redirect(url_for("show_lands"))
    lands_col.delete_one({"_id": ObjectId(land_id)})
    flash("Land deleted successfully", "success")
    return redirect(url_for("show_lands"))

@app.route("/my_lands")
@login_required
def my_lands():
    sid = session.get("user_id")
    query = {}
    if sid is None:
        query = {"user_id": session.get("user_oid")}
    else:
        try:
            intval = int(sid)
            query = {"$or": [{"user_id": intval}, {"user_id": str(sid)}, {"user_id": session.get("user_oid")}]}
        except Exception:
            query = {"$or": [{"user_id": str(sid)}, {"user_id": session.get("user_oid")}]}
    lands = [convert_doc(l) for l in lands_col.find(query).sort("_id", -1)]
    return render_template("my_lands.html", lands=lands)

@app.route("/search", methods=["GET", "POST"])
@login_required
def search_land():
    if request.method == "POST":
        reg_id = request.form.get("registration_id", "").strip().upper()
        if not reg_id:
            flash("Please enter a Registration ID", "warning")
            return redirect(url_for("search_land"))
        land = lands_col.find_one({"registration_id": reg_id})
        if land:
            return redirect(url_for("view_land", land_id=str(land["_id"])))
        flash("No land found with that Registration ID", "danger")
        return redirect(url_for("search_land"))
    return render_template("search_land.html")

# ---------- Tokenize ----------
@app.route("/tokenize/<land_id>", methods=["POST"])
@login_required
def tokenize(land_id):
    try:
        land = lands_col.find_one({"_id": ObjectId(land_id)})
    except Exception:
        land = None
    if not land:
        flash("Land not found", "warning")
        return redirect(url_for("show_lands"))
    if session.get("role") != "admin" and str(land.get("user_id")) != str(session.get("user_id")):
        flash("You are not authorized to tokenize this land", "danger")
        return redirect(url_for("show_lands"))

    tokens_col.insert_one({
        "land_id": str(land["_id"]),
        "owner_id": session.get("user_id"),
        "created_at": datetime.utcnow()
    })
    flash("Land successfully tokenized!", "success")
    return redirect(url_for("show_lands"))

# ---------- Admin ----------
@app.route("/admin")
@admin_required
def admin():
    total_lands = lands_col.count_documents({})
    total_tokens = tokens_col.count_documents({})
    users = list(users_col.find().limit(100))
    return render_template("admin.html", total_lands=total_lands, total_tokens=total_tokens, users=users)

@app.route("/users")
@admin_required
def show_users():
    users = list(users_col.find().limit(500))
    return render_template("users.html", users=users)

@app.route("/tokens")
@login_required
def show_tokens():
    tokens = list(tokens_col.find().limit(500))
    return render_template("tokens.html", tokens=tokens)

@app.route("/frauds")
@admin_required
def show_frauds():
    fr = list(fraud_col.find().limit(200))
    return render_template("frauds.html", frauds=fr)

@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

@app.route("/howitworks")
def howitworks():
    return render_template("howitworks.html")

# ---------- RUN ----------
if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("PORT", 8545)))
