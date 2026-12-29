"""
database.py
-----------
MongoDB Atlas (PyMongo) database layer for LifeLink – Community Blood Donor
and Emergency Volunteer Network.

Configuration is loaded from `.env`:
    MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
    MONGODB_DB_NAME=lifelink

Uses simple auto-increment integer IDs (via a `counters` collection) so URLs
like `/requests/1/accept` stay readable and easy to explain in a college viva.
"""

import os
from datetime import datetime, timedelta

from dotenv import load_dotenv
from pymongo import MongoClient, ReturnDocument, ASCENDING
from pymongo.errors import ConfigurationError, PyMongoError
from werkzeug.security import generate_password_hash

# Load variables from .env file in the project root
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

MONGODB_URI = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DB_NAME = os.environ.get("MONGODB_DB_NAME", "lifelink").strip() or "lifelink"

_client = None
_db = None


def is_placeholder_uri(uri):
    """Return True if MONGODB_URI is empty or still contains placeholder text."""
    if not uri:
        return True
    markers = ("YOUR_USERNAME", "YOUR_PASSWORD", "YOUR_CLUSTER", "<username>", "<password>")
    return any(m in uri for m in markers)


def get_db():
    """
    Return the shared MongoDB database handle.
    Raises RuntimeError with a clear setup message if MONGODB_URI is missing/invalid.
    """
    global _client, _db
    if _db is not None:
        return _db

    uri = os.environ.get("MONGODB_URI", "").strip()
    if is_placeholder_uri(uri):
        raise RuntimeError(
            "MONGODB_URI is not configured yet. Open `.env` in the lifelink folder "
            "and paste your MongoDB Atlas connection string."
        )

    try:
        _client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        _db = _client[os.environ.get("MONGODB_DB_NAME", "lifelink").strip() or "lifelink"]
        return _db
    except (ConfigurationError, PyMongoError) as exc:
        raise RuntimeError(f"Could not initialize MongoDB client: {exc}") from exc


def next_id(db, counter_name):
    """Atomically increment and return the next integer ID for a collection."""
    counter = db.counters.find_one_and_update(
        {"_id": counter_name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(counter["seq"])


def init_db():
    """
    Connect to MongoDB, create helpful unique indexes, and seed initial starter
    accounts & sample records ONLY if the `users` collection is empty.
    """
    db = get_db()
    # Verify real connectivity right away
    db.command("ping")

    # Create unique indexes for fast lookups and data integrity
    db.users.create_index([("id", ASCENDING)], unique=True)
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.requests.create_index([("id", ASCENDING)], unique=True)
    db.donations.create_index([("id", ASCENDING)], unique=True)
    db.request_responses.create_index(
        [("request_id", ASCENDING), ("responder_id", ASCENDING)],
        unique=True,
    )
    db.notifications.create_index([("id", ASCENDING)], unique=True)
    db.contact_messages.create_index([("id", ASCENDING)], unique=True)

    # Ensure the single Admin account always exists (no fake donors/volunteers/requests)
    _ensure_admin(db)


def _ensure_admin(db):
    """Create the default Admin account if it does not already exist."""
    if db.users.find_one({"email": "admin@lifelink.org"}):
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.users.insert_one({
        "id": next_id(db, "users"),
        "full_name": "LifeLink Admin",
        "email": "admin@lifelink.org",
        "phone": "9000000001",
        "password_hash": generate_password_hash("Admin@123"),
        "role": "admin",
        "age": None,
        "gender": None,
        "weight_kg": None,
        "blood_group": None,
        "area": "Headquarters",
        "latitude": None,
        "longitude": None,
        "skills": "",
        "last_donation_date": None,
        "is_available": 1,
        "is_verified": 1,
        "created_at": now,
    })


if __name__ == "__main__":
    init_db()
    print(f"MongoDB connected and initialized (database: {MONGODB_DB_NAME})")
