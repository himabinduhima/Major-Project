import os
import json
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from pymongo import MongoClient
from bson.objectid import ObjectId
from dotenv import load_dotenv
from web3 import Web3
from datetime import datetime
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- CONFIG ----------------
load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "land_registry")
WEB3_PROVIDER = os.getenv("WEB3_PROVIDER", "http://127.0.0.1:8545")
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")
CONTRACT_ABI_PATH = os.getenv("CONTRACT_ABI_PATH", "contracts/contract_abi.json")
OWNER_PRIVATE_KEY = os.getenv("OWNER_PRIVATE_KEY", "")
OWNER_ADDRESS = os.getenv("OWNER_ADDRESS", "")

# ---------- DB ----------
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
users_col = db["users"]
lands_col = db["lands"]
tokens_col = db["tokens"]
fraud_col = db["fraud_reports"]

# ---------- Web3 ----------
w3 = Web3(Web3.HTTPProvider(WEB3_PROVIDER))

contract = None
if CONTRACT_ADDRESS and Path(CONTRACT_ABI_PATH).exists():
    try:
        with open(CONTRACT_ABI_PATH, "r") as f:
            abi = json.load(f)
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(CONTRACT_ADDRESS), abi=abi
        )
    except Exception as e:
        print("Could not load contract ABI:", e)

# ---------- Flask ----------
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", "dev-secret-key")  # change in prod

# ---------- make datetime available ----------
@app.context_processor
def inject_datetime():
    return {"datetime": datetime}

# ---------------- Helpers ----------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("You must log in first", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

def lookup_owner_name(land):
    user_id = land.get("user_id") or land.get("owner_id")
    owner_name = "Unknown Owner"
    if user_id:
        try:
            if ObjectId.is_valid(str(user_id)):
                user = users_col.find_one({"_id": ObjectId(user_id)})
            else:
                user = users_col.find_one({"username": user_id})
            if user:
                owner_name = user.get("name") or user.get("username") or owner_name
        except Exception:
            pass
    return owner_name

def convert_doc(doc):
    doc["_id"] = str(doc["_id"])
    doc["owner"] = lookup_owner_name(doc)
    return doc

# ---------------- Blockchain Helper ----------------
def tokenise_property_on_chain(land_doc):
    if not contract:
        raise RuntimeError("Smart contract not configured (missing ABI/address)")

    metadata = {
        "land_id": str(land_doc.get("land_id", land_doc.get("_id"))),
        "location": land_doc.get("location"),
        "area": land_doc.get("area_sqft"),
        "timestamp": datetime.utcnow().isoformat(),
    }
    metadata_json = json.dumps(metadata)

    nonce = w3.eth.get_transaction_count(Web3.to_checksum_address(OWNER_ADDRESS))
    txn = contract.functions.mintPropertyToken(
        Web3.to_checksum_address(OWNER_ADDRESS), metadata_json
    ).build_transaction(
        {
            "from": Web3.to_checksum_address(OWNER_ADDRESS),
            "nonce": nonce,
            "gas": 500000,
            "gasPrice": w3.to_wei("1", "gwei"),
        }
    )
    signed = w3.eth.account.sign_transaction(txn, private_key=OWNER_PRIVATE_KEY)
    tx_hash = w3.eth.send_raw_transaction(signed.rawTransaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    return receipt

# ---------------- AUTH ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        user = users_col.find_one({"username": username})
        if user and check_password_hash(user["password"], password):
            session["user_id"] = str(user["_id"])
            session["username"] = user["username"]
            session["role"] = user.get("role", "user")
            flash("Login successful!", "success")
            return redirect(url_for("index"))
        else:
            flash("Invalid username or password", "warning")

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if users_col.find_one({"username": username}):
            flash("Username already taken", "warning")
            return redirect(url_for("register"))

        hashed_pw = generate_password_hash(password)
        users_col.insert_one(
            {"username": username, "password": hashed_pw, "role": "user"}
        )
        flash("Registration successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("index"))

# ---------------- ROUTES ----------------
@app.route("/")
def index():
    lands_cursor = lands_col.find().sort("_id", -1).limit(8)
    lands = [convert_doc(l) for l in lands_cursor]
    return render_template("index.html", lands=lands)

@app.route("/howitworks")
def howitworks():
    return render_template("howitworks.html")

@app.route("/lands")
def show_lands():
    lands_cursor = lands_col.find().sort("_id", -1).limit(200)
    lands = [convert_doc(l) for l in lands_cursor]
    return render_template("lands.html", lands=lands)

@app.route("/lands/<id>")
def land_detail(id):
    try:
        doc = lands_col.find_one({"_id": ObjectId(id)})
    except Exception:
        doc = None
    if not doc:
        return "Land not found", 404
    doc = convert_doc(doc)
    return render_template("land_detail.html", land=doc)

@app.route("/lands/add", methods=["GET", "POST"])
@login_required
def add_land():
    if request.method == "POST":
        data = {
            "user_id": session.get("user_id"),
            "location": request.form.get("location"),
            "city": request.form.get("city"),
            "state": request.form.get("state"),
            "country": request.form.get("country", "India"),
            "address": request.form.get("address"),
            "latitude": request.form.get("latitude") or 0,
            "longitude": request.form.get("longitude") or 0,
            "price": request.form.get("price") or 0,
            "registration_date": datetime.utcnow().isoformat(),
        }
        lands_col.insert_one(data)
        flash("Land added successfully.", "success")
        return redirect(url_for("show_lands"))
    return render_template("add_land.html")

# ----- Delete Land -----
@app.route("/lands/delete/<id>", methods=["POST"])
@login_required
def delete_land(id):
    land = lands_col.find_one({"_id": ObjectId(id)})
    if not land:
        flash("Land not found.", "warning")
        return redirect(url_for("show_lands"))

    # Only owner or admin can delete
    if session.get("role") != "admin" and str(land.get("user_id")) != session.get("user_id"):
        flash("You are not authorized to delete this land.", "danger")
        return redirect(url_for("show_lands"))

    lands_col.delete_one({"_id": ObjectId(id)})
    flash("Land deleted successfully.", "success")
    return redirect(url_for("show_lands"))

@app.route("/users")
def show_users():
    users = list(users_col.find().limit(200))
    return render_template("users.html", users=users)

@app.route("/tokens")
def show_tokens():
    tokens = list(tokens_col.find().limit(200))
    return render_template("tokens.html", tokens=tokens)

@app.route("/tokenize/<land_id>", methods=["POST"])
@login_required
def tokenize_endpoint(land_id):
    land = lands_col.find_one({"_id": ObjectId(land_id)})
    if not land:
        return jsonify({"error": "Land not found"}), 404
    try:
        receipt = tokenise_property_on_chain(land)
        tokens_col.insert_one(
            {
                "land_db_id": str(land["_id"]),
                "tx_hash": receipt.transactionHash.hex(),
                "blockNumber": receipt.blockNumber,
                "timestamp": datetime.utcnow(),
                "user_id": session.get("user_id"),
            }
        )
        return jsonify({"success": True, "tx": receipt.transactionHash.hex()})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/frauds")
def show_frauds():
    fr = list(fraud_col.find().limit(200))
    return render_template("frauds.html", frauds=fr)

@app.route("/search", methods=["GET", "POST"])
def search():
    result = None
    if request.method == "POST":
        query = request.form.get("query", "").strip()
        token = tokens_col.find_one({"tx_hash": query})
        if token:
            result = {"type": "token", "data": token}
        else:
            try:
                result = lands_col.find_one({"_id": ObjectId(query)})
            except Exception:
                result = lands_col.find_one({"land_id": query})
            if result:
                result = {"type": "land", "data": result}
    return render_template("search.html", result=result)

@app.route("/api/lands")
def api_lands():
    docs = [convert_doc(l) for l in lands_col.find().limit(500)]
    return jsonify(docs)

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True, port=5000)
