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

    # Seed starter records only once when the database is empty
    if db.users.count_documents({}) == 0:
        _seed_data(db)


def _seed_data(db):
    """Insert realistic initial accounts and community records for immediate testing."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    days_ago = lambda d: (datetime.now() - timedelta(days=d)).strftime("%Y-%m-%d")

    seed_users = [
        {
            "full_name": "LifeLink Admin", "email": "admin@lifelink.org", "phone": "9000000001",
            "password": "Admin@123", "role": "admin", "age": 32, "gender": "Female",
            "weight_kg": 60, "blood_group": None, "area": "MG Road, Bengaluru",
            "latitude": 12.9756, "longitude": 77.6066, "skills": "",
            "last_donation_date": None, "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Aarav Sharma", "email": "aarav@lifelink.org", "phone": "9876543210",
            "password": "Donor@123", "role": "donor", "age": 24, "gender": "Male",
            "weight_kg": 68, "blood_group": "O-", "area": "Indiranagar",
            "latitude": 12.9784, "longitude": 77.6408, "skills": "",
            "last_donation_date": days_ago(110), "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Priya Nair", "email": "priya@lifelink.org", "phone": "9876543211",
            "password": "Donor@123", "role": "donor", "age": 22, "gender": "Female",
            "weight_kg": 54, "blood_group": "A+", "area": "Koramangala",
            "latitude": 12.9352, "longitude": 77.6245, "skills": "",
            "last_donation_date": days_ago(140), "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Rohan Verma", "email": "rohan@lifelink.org", "phone": "9876543212",
            "password": "Donor@123", "role": "donor", "age": 27, "gender": "Male",
            "weight_kg": 72, "blood_group": "B+", "area": "Jayanagar",
            "latitude": 12.9250, "longitude": 77.5938, "skills": "",
            "last_donation_date": days_ago(45), "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Meera Iyer", "email": "meera@lifelink.org", "phone": "9876543213",
            "password": "Donor@123", "role": "donor", "age": 25, "gender": "Female",
            "weight_kg": 58, "blood_group": "O+", "area": "Malleshwaram",
            "latitude": 13.0031, "longitude": 77.5643, "skills": "",
            "last_donation_date": None, "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Karthik Reddy", "email": "karthik@lifelink.org", "phone": "9876543214",
            "password": "Donor@123", "role": "donor", "age": 29, "gender": "Male",
            "weight_kg": 75, "blood_group": "AB+", "area": "Whitefield",
            "latitude": 12.9698, "longitude": 77.7499, "skills": "",
            "last_donation_date": days_ago(120), "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Sneha Kulkarni", "email": "sneha@lifelink.org", "phone": "9876543215",
            "password": "Donor@123", "role": "donor", "age": 23, "gender": "Female",
            "weight_kg": 51, "blood_group": "A-", "area": "Hebbal",
            "latitude": 13.0358, "longitude": 77.5970, "skills": "",
            "last_donation_date": days_ago(150), "is_available": 1, "is_verified": 0,
        },
        {
            "full_name": "Vikram Joshi", "email": "vikram@lifelink.org", "phone": "9876543216",
            "password": "Donor@123", "role": "donor", "age": 31, "gender": "Male",
            "weight_kg": 70, "blood_group": "B-", "area": "BTM Layout",
            "latitude": 12.9166, "longitude": 77.6101, "skills": "",
            "last_donation_date": days_ago(100), "is_available": 0, "is_verified": 1,
        },
        {
            "full_name": "Ananya Rao", "email": "ananya@lifelink.org", "phone": "9880011223",
            "password": "Vol@123", "role": "volunteer", "age": 21, "gender": "Female",
            "weight_kg": 52, "blood_group": None, "area": "Indiranagar",
            "latitude": 12.9719, "longitude": 77.6412, "skills": "first aid,coordination",
            "last_donation_date": None, "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Siddharth Menon", "email": "sid@lifelink.org", "phone": "9880011224",
            "password": "Vol@123", "role": "volunteer", "age": 24, "gender": "Male",
            "weight_kg": 66, "blood_group": None, "area": "Koramangala",
            "latitude": 12.9345, "longitude": 77.6200, "skills": "transport,first aid",
            "last_donation_date": None, "is_available": 1, "is_verified": 1,
        },
        {
            "full_name": "Neha Gupta", "email": "requester@lifelink.org", "phone": "9900112233",
            "password": "Req@123", "role": "requester", "age": 34, "gender": "Female",
            "weight_kg": 59, "blood_group": None, "area": "Jayanagar",
            "latitude": 12.9299, "longitude": 77.5838, "skills": "",
            "last_donation_date": None, "is_available": 1, "is_verified": 1,
        },
    ]

    users_by_email = {}
    for u in seed_users:
        uid = next_id(db, "users")
        password = u.pop("password")
        doc = {
            "id": uid,
            **u,
            "email": u["email"].lower(),
            "password_hash": generate_password_hash(password),
            "created_at": now,
        }
        db.users.insert_one(doc)
        users_by_email[doc["email"]] = uid

    aarav_id = users_by_email["aarav@lifelink.org"]
    priya_id = users_by_email["priya@lifelink.org"]
    rohan_id = users_by_email["rohan@lifelink.org"]
    karthik_id = users_by_email["karthik@lifelink.org"]
    ananya_id = users_by_email["ananya@lifelink.org"]
    req_id = users_by_email["requester@lifelink.org"]

    # Seed Emergency Requests
    seed_requests = [
        {
            "requester_id": req_id, "blood_group": "A+", "units": 2,
            "hospital": "St. John's Medical College Hospital", "area": "Koramangala",
            "latitude": 12.9298, "longitude": 77.6203, "urgency": "Critical",
            "contact_phone": "9900112233",
            "notes": "Urgent surgery scheduled tonight. Family is at Ward 3B.",
            "status": "Open", "is_verified": 1, "created_at": now,
        },
        {
            "requester_id": req_id, "blood_group": "O-", "units": 1,
            "hospital": "Manipal Hospital", "area": "Indiranagar",
            "latitude": 12.9592, "longitude": 77.6480, "urgency": "High",
            "contact_phone": "9900112233",
            "notes": "Emergency trauma care requirement.",
            "status": "Open", "is_verified": 1, "created_at": now,
        },
        {
            "requester_id": req_id, "blood_group": "B+", "units": 1,
            "hospital": "Jayadeva Hospital", "area": "Jayanagar",
            "latitude": 12.9186, "longitude": 77.5994, "urgency": "Normal",
            "contact_phone": "9900112233",
            "notes": "Scheduled procedure tomorrow morning.",
            "status": "Completed", "is_verified": 1,
            "created_at": days_ago(12) + " 10:15:00",
        },
    ]
    req_ids = []
    for r in seed_requests:
        rid = next_id(db, "requests")
        r["id"] = rid
        db.requests.insert_one(r)
        req_ids.append(rid)

    # Seed Donation History
    seed_donations = [
        {"donor_id": aarav_id, "request_id": None, "donation_date": days_ago(110), "units": 1, "hospital": "Manipal Hospital", "notes": "Routine voluntary donation"},
        {"donor_id": aarav_id, "request_id": None, "donation_date": days_ago(220), "units": 1, "hospital": "Red Cross Blood Bank", "notes": "College blood drive"},
        {"donor_id": priya_id, "request_id": None, "donation_date": days_ago(140), "units": 1, "hospital": "St. John's Hospital", "notes": "Community camp"},
        {"donor_id": rohan_id, "request_id": req_ids[2], "donation_date": days_ago(45), "units": 1, "hospital": "Jayadeva Hospital", "notes": "Emergency response"},
        {"donor_id": karthik_id, "request_id": None, "donation_date": days_ago(120), "units": 1, "hospital": "Columbia Asia Whitefield", "notes": "Voluntary donation"},
    ]
    for d in seed_donations:
        d["id"] = next_id(db, "donations")
        db.donations.insert_one(d)

    # Seed Starter Notifications
    seed_notifs = [
        {
            "user_id": aarav_id, "request_id": req_ids[0],
            "title": "Critical A+ Blood Needed",
            "message": "Your O- blood group matches an urgent A+ request at St. John's Medical College Hospital (Koramangala).",
            "is_read": 0, "created_at": now,
        },
        {
            "user_id": aarav_id, "request_id": req_ids[1],
            "title": "High Priority O- Blood Needed",
            "message": "Manipal Hospital (Indiranagar) needs 1 unit of O- blood.",
            "is_read": 0, "created_at": now,
        },
        {
            "user_id": ananya_id, "request_id": req_ids[0],
            "title": "Emergency Volunteer Task",
            "message": "Coordination & transport support requested for St. John's Medical College Hospital (Koramangala).",
            "is_read": 0, "created_at": now,
        },
    ]
    for n in seed_notifs:
        n["id"] = next_id(db, "notifications")
        db.notifications.insert_one(n)


if __name__ == "__main__":
    init_db()
    print(f"MongoDB connected and initialized (database: {MONGODB_DB_NAME})")
