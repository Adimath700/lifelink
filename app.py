"""
app.py
------
Main Flask server for LifeLink – Community Blood Donor and Emergency Volunteer Network.
Connected to MongoDB Atlas via PyMongo (configured in `.env`).

Run locally with one command:
    py app.py
"""

import os
import re
from datetime import datetime
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify
)
from pymongo import DESCENDING
from pymongo.errors import PyMongoError
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db, init_db, next_id
from compatibility import (
    BLOOD_GROUPS,
    check_donor_eligibility,
    calculate_next_eligible_date,
    get_compatible_donors,
    get_compatible_recipients,
    can_donate_to,
    mask_phone,
)

# Load environment variables from .env
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

app = Flask(__name__)
app.secret_key = os.environ.get("LIFELINK_SECRET_KEY", "lifelink-local-dev-secret-2026")

# Attempt to initialize MongoDB indexes & seed data on startup
try:
    init_db()
    print("[LifeLink] Connected to MongoDB Atlas successfully.")
except (RuntimeError, PyMongoError) as exc:
    print(f"[LifeLink] MongoDB setup notice: {exc}")


# ---------------------------------------------------------------------------
# Helper Functions & Role-Based Access Control Decorators
# ---------------------------------------------------------------------------

URGENCY_ORDER = {"Critical": 1, "High": 2, "Normal": 3}

# Lightweight area coordinate lookup used only as a manual fallback if GPS is declined
AREA_COORDS_FALLBACK = {
    "indiranagar": (12.9784, 77.6408),
    "koramangala": (12.9352, 77.6245),
    "jayanagar": (12.9250, 77.5938),
    "malleshwaram": (13.0031, 77.5643),
    "whitefield": (12.9698, 77.7499),
    "hebbal": (13.0358, 77.5970),
    "btm layout": (12.9166, 77.6101),
    "mg road": (12.9756, 77.6066),
}


def get_current_user():
    """Return the logged-in user's MongoDB document, or None if logged out."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    db = get_db()
    return db.users.find_one({"id": int(user_id)})


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth", mode="login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Protect a route so only users with one of `allowed_roles` can open it."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth", mode="login", next=request.path))
            if user["role"] not in allowed_roles:
                flash(
                    f"Access denied. That page is restricted to: {', '.join(r.title() for r in allowed_roles)}.",
                    "error"
                )
                return redirect(url_for("dashboard_redirect"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def is_valid_email(email):
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (email or "").strip()))


def is_valid_phone(phone):
    digits = re.sub(r"\D", "", phone or "")
    return 10 <= len(digits) <= 13


def create_notification(db, user_id, request_id, title, message):
    """Insert an in-app notification document into MongoDB."""
    db.notifications.insert_one({
        "id": next_id(db, "notifications"),
        "user_id": user_id,
        "request_id": request_id,
        "title": title,
        "message": message,
        "is_read": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })


def sort_requests_by_urgency(req_list):
    """Sort requests by urgency (Critical -> High -> Normal), then newest first."""
    return sorted(
        req_list,
        key=lambda r: (URGENCY_ORDER.get(r.get("urgency"), 9), -int(r.get("id", 0))),
    )


@app.context_processor
def inject_globals():
    """Make current user, unread notification count, and helpers available in all templates."""
    user = None
    unread_count = 0
    recent_notifications = []
    try:
        user = get_current_user()
        if user:
            db = get_db()
            unread_count = db.notifications.count_documents(
                {"user_id": user["id"], "is_read": 0}
            )
            recent_notifications = list(
                db.notifications.find({"user_id": user["id"]})
                .sort("id", DESCENDING)
                .limit(5)
            )
    except (RuntimeError, PyMongoError):
        pass

    return {
        "current_user": user,
        "unread_notifications": unread_count,
        "recent_notifications": recent_notifications,
        "blood_groups": BLOOD_GROUPS,
        "mask_phone": mask_phone,
    }


@app.errorhandler(RuntimeError)
@app.errorhandler(PyMongoError)
def handle_db_error(err):
    """Show a clean, readable message if MongoDB Atlas is not yet configured."""
    return (
        render_template(
            "coming_soon.html",
            page_title="Connect MongoDB Atlas",
            phase_label="Database Setup",
            role_badge="Configuration Required",
            description=(
                f"{err} Open the `.env` file in the lifelink folder, paste your real "
                "MongoDB Atlas connection string into MONGODB_URI, and restart `py app.py`."
            ),
        ),
        503,
    )


# ---------------------------------------------------------------------------
# Health Check Endpoint
# ---------------------------------------------------------------------------

@app.route("/api/health")
def api_health():
    """Verify live MongoDB Atlas connectivity."""
    try:
        db = get_db()
        db.command("ping")
        return jsonify({
            "status": "ok",
            "database": "mongodb",
            "db_name": db.name,
            "users": db.users.count_documents({}),
            "requests": db.requests.count_documents({}),
        })
    except (RuntimeError, PyMongoError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 503


# ---------------------------------------------------------------------------
# Public Pages
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    """Home page displaying live counts directly from MongoDB."""
    db = get_db()
    stats = {
        "available_donors": db.users.count_documents({"role": "donor", "is_available": 1}),
        "active_volunteers": db.users.count_documents({"role": "volunteer", "is_available": 1}),
        "open_requests": db.requests.count_documents({"status": {"$in": ["Open", "Accepted"]}}),
        "fulfilled_requests": db.requests.count_documents({"status": "Completed"}),
    }
    urgent_requests = sort_requests_by_urgency(
        list(db.requests.find({"status": {"$in": ["Open", "Accepted"]}}))
    )[:3]
    return render_template("index.html", stats=stats, urgent_requests=urgent_requests)


@app.route("/about", methods=["GET", "POST"])
def about():
    """About LifeLink page with a real Contact form stored in MongoDB."""
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()

        if not all([name, email, subject, message]):
            flash("Please fill in all fields before sending your message.", "error")
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", "error")
        else:
            db = get_db()
            db.contact_messages.insert_one({
                "id": next_id(db, "contact_messages"),
                "name": name,
                "email": email,
                "subject": subject,
                "message": message,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            flash("Thank you! Your message has been saved in our database.", "success")
            return redirect(url_for("about"))

    return render_template("about.html")


# ---------------------------------------------------------------------------
# Authentication: Login / Register / Logout
# ---------------------------------------------------------------------------

@app.route("/auth", methods=["GET", "POST"])
def auth():
    """Unified split-screen Login and Registration page."""
    mode = request.args.get("mode", "login")
    default_role = request.args.get("role", "donor")
    if mode not in ("login", "register"):
        mode = "login"
    if default_role not in ("donor", "volunteer", "requester"):
        default_role = "donor"

    if request.method == "POST":
        action = request.form.get("action", "login")
        if action == "login":
            return _handle_login()
        elif action == "register":
            return _handle_register()

    return render_template("auth.html", mode=mode, default_role=default_role, form_data={})


@app.route("/login")
def login_redirect():
    return redirect(url_for("auth", mode="login"))


@app.route("/register")
def register_redirect():
    role = request.args.get("role", "donor")
    return redirect(url_for("auth", mode="register", role=role))


def _handle_login():
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not email or not password:
        flash("Please enter both your email and password.", "error")
        return render_template("auth.html", mode="login", default_role="donor", form_data={"email": email})

    db = get_db()
    user = db.users.find_one({"email": email})

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Invalid email or password. Please try again.", "error")
        return render_template("auth.html", mode="login", default_role="donor", form_data={"email": email})

    session["user_id"] = user["id"]
    session["user_role"] = user["role"]
    flash(f"Welcome back, {user['full_name']}!", "success")

    next_url = request.args.get("next")
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("dashboard_redirect"))


def _handle_register():
    form_data = {
        "full_name": (request.form.get("full_name") or "").strip(),
        "email": (request.form.get("email") or "").strip().lower(),
        "phone": (request.form.get("phone") or "").strip(),
        "role": (request.form.get("role") or "donor").strip().lower(),
        "area": (request.form.get("area") or "").strip(),
        "age": (request.form.get("age") or "").strip(),
        "gender": (request.form.get("gender") or "").strip(),
        "weight_kg": (request.form.get("weight_kg") or "").strip(),
        "blood_group": (request.form.get("blood_group") or "").strip(),
        "skills": ",".join(request.form.getlist("skills")),
    }
    password = request.form.get("password") or ""
    confirm_password = request.form.get("confirm_password") or ""

    if form_data["role"] not in ("donor", "volunteer", "requester"):
        form_data["role"] = "donor"

    errors = []
    if len(form_data["full_name"]) < 2:
        errors.append("Please enter your full name.")
    if not is_valid_email(form_data["email"]):
        errors.append("Please enter a valid email address.")
    if not is_valid_phone(form_data["phone"]):
        errors.append("Please enter a valid 10-digit phone number.")
    if len(password) < 6:
        errors.append("Password must be at least 6 characters long.")
    if password != confirm_password:
        errors.append("Passwords do not match.")
    if not form_data["area"]:
        errors.append("Please enter your area / neighborhood.")

    age_val = None
    weight_val = None
    blood_group_val = None
    gender_val = form_data["gender"] or None

    if form_data["role"] == "donor":
        if form_data["blood_group"] not in BLOOD_GROUPS:
            errors.append("Please select a valid blood group.")
        else:
            blood_group_val = form_data["blood_group"]

        if gender_val not in ("Male", "Female", "Other"):
            errors.append("Please select your gender (used to calculate the 90/120 day donation interval).")

        ok, msg = check_donor_eligibility(form_data["age"], form_data["weight_kg"])
        if not ok:
            errors.append(msg)
        else:
            age_val = int(form_data["age"])
            weight_val = float(form_data["weight_kg"])

    skills_val = form_data["skills"] if form_data["role"] == "volunteer" else ""

    if errors:
        for err in errors:
            flash(err, "error")
        return render_template("auth.html", mode="register", default_role=form_data["role"], form_data=form_data)

    db = get_db()
    if db.users.find_one({"email": form_data["email"]}):
        flash("An account with this email already exists. Please log in.", "error")
        return render_template("auth.html", mode="register", default_role=form_data["role"], form_data=form_data)

    fallback = AREA_COORDS_FALLBACK.get(form_data["area"].lower())
    lat, lng = fallback if fallback else (None, None)

    new_user_id = next_id(db, "users")
    db.users.insert_one({
        "id": new_user_id,
        "full_name": form_data["full_name"],
        "email": form_data["email"],
        "phone": form_data["phone"],
        "password_hash": generate_password_hash(password),
        "role": form_data["role"],
        "age": age_val,
        "gender": gender_val,
        "weight_kg": weight_val,
        "blood_group": blood_group_val,
        "area": form_data["area"],
        "latitude": lat,
        "longitude": lng,
        "skills": skills_val,
        "last_donation_date": None,
        "is_available": 1,
        "is_verified": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })

    session["user_id"] = new_user_id
    session["user_role"] = form_data["role"]
    flash("Account created successfully! Welcome to LifeLink.", "success")
    return redirect(url_for("dashboard_redirect"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard_redirect():
    role = session.get("user_role")
    if role == "donor":
        return redirect(url_for("donor_dashboard"))
    if role == "volunteer":
        return redirect(url_for("volunteer_dashboard"))
    if role == "requester":
        return redirect(url_for("requester_dashboard"))
    if role == "admin":
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("home"))


# ---------------------------------------------------------------------------
# Role-Protected Dashboards (Donor, Volunteer, Requester)
# ---------------------------------------------------------------------------

def _attach_requester_and_response(db, req_docs, responder_id):
    """Enrich request docs with requester_name and the current user's response status."""
    responses_map = {
        r["request_id"]: r
        for r in db.request_responses.find({"responder_id": responder_id})
    }
    requester_ids = list({r["requester_id"] for r in req_docs})
    requesters_map = {
        u["id"]: u["full_name"]
        for u in db.users.find({"id": {"$in": requester_ids}}, {"id": 1, "full_name": 1})
    } if requester_ids else {}

    enriched = []
    for req in req_docs:
        row = dict(req)
        resp = responses_map.get(req["id"])
        row["requester_name"] = requesters_map.get(req["requester_id"], "Community Member")
        row["my_response_status"] = resp["status"] if resp else None
        row["my_accepted_at"] = resp.get("accepted_at") if resp else None
        row["my_completed_at"] = resp.get("completed_at") if resp else None
        enriched.append(row)
    return enriched


@app.route("/donor")
@role_required("donor")
def donor_dashboard():
    user = get_current_user()
    db = get_db()

    eligibility = calculate_next_eligible_date(user.get("last_donation_date"), user.get("gender"))
    compatible_recipients = get_compatible_recipients(user.get("blood_group"))

    donations = list(
        db.donations.find({"donor_id": user["id"]}).sort([("donation_date", DESCENDING), ("id", DESCENDING)])
    )

    my_req_ids = [
        r["request_id"] for r in db.request_responses.find({"responder_id": user["id"]}, {"request_id": 1})
    ]
    raw_requests = list(
        db.requests.find({"$or": [{"status": {"$in": ["Open", "Accepted"]}}, {"id": {"$in": my_req_ids}}]})
    )
    all_requests = sort_requests_by_urgency(_attach_requester_and_response(db, raw_requests, user["id"]))

    matching_requests = []
    accepted_requests = []
    for row in all_requests:
        is_compatible = can_donate_to(user.get("blood_group"), row.get("blood_group"))
        if not is_compatible and not row["my_response_status"]:
            continue

        if row["my_response_status"] in ("Accepted", "Completed"):
            row["display_phone"] = row["contact_phone"]
            row["phone_revealed"] = True
            accepted_requests.append(row)
        else:
            row["display_phone"] = mask_phone(row["contact_phone"])
            row["phone_revealed"] = False
            matching_requests.append(row)

    return render_template(
        "donor_dashboard.html",
        user=user,
        eligibility=eligibility,
        compatible_recipients=compatible_recipients,
        donations=donations,
        matching_requests=matching_requests,
        accepted_requests=accepted_requests,
        today=datetime.now().strftime("%Y-%m-%d"),
    )


@app.route("/donor/toggle-availability", methods=["POST"])
@role_required("donor")
def donor_toggle_availability():
    db = get_db()
    user = get_current_user()
    new_val = 0 if user.get("is_available") else 1
    db.users.update_one({"id": user["id"]}, {"$set": {"is_available": new_val}})
    flash(f"Your donor status is now set to {'Available' if new_val else 'Unavailable'}.", "success")
    return redirect(url_for("donor_dashboard"))


@app.route("/donor/log-donation", methods=["POST"])
@role_required("donor")
def donor_log_donation():
    user = get_current_user()
    donation_date = (request.form.get("donation_date") or "").strip()
    hospital = (request.form.get("hospital") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    try:
        units = max(1, min(int(request.form.get("units") or 1), 2))
    except ValueError:
        units = 1

    if not donation_date or not hospital:
        flash("Please provide both the donation date and hospital / blood bank name.", "error")
        return redirect(url_for("donor_dashboard"))

    try:
        datetime.strptime(donation_date, "%Y-%m-%d")
    except ValueError:
        flash("Please enter a valid date (YYYY-MM-DD).", "error")
        return redirect(url_for("donor_dashboard"))

    db = get_db()
    db.donations.insert_one({
        "id": next_id(db, "donations"),
        "donor_id": user["id"],
        "request_id": None,
        "donation_date": donation_date,
        "units": units,
        "hospital": hospital,
        "notes": notes,
    })

    latest_doc = db.donations.find_one(
        {"donor_id": user["id"]}, sort=[("donation_date", DESCENDING)]
    )
    if latest_doc:
        db.users.update_one(
            {"id": user["id"]},
            {"$set": {"last_donation_date": latest_doc["donation_date"]}},
        )

    flash("Donation logged! Your next eligible donation date has been updated.", "success")
    return redirect(url_for("donor_dashboard"))


@app.route("/volunteer")
@role_required("volunteer")
def volunteer_dashboard():
    user = get_current_user()
    current_skills = [s.strip() for s in (user.get("skills") or "").split(",") if s.strip()]
    db = get_db()

    my_req_ids = [
        r["request_id"] for r in db.request_responses.find({"responder_id": user["id"]}, {"request_id": 1})
    ]
    raw_tasks = list(
        db.requests.find({"$or": [{"status": {"$in": ["Open", "Accepted"]}}, {"id": {"$in": my_req_ids}}]})
    )
    all_tasks = sort_requests_by_urgency(_attach_requester_and_response(db, raw_tasks, user["id"]))

    available_tasks, my_active_tasks, completed_tasks = [], [], []
    for row in all_tasks:
        if row["my_response_status"] == "Accepted":
            row["display_phone"] = row["contact_phone"]
            row["phone_revealed"] = True
            my_active_tasks.append(row)
        elif row["my_response_status"] == "Completed":
            row["display_phone"] = row["contact_phone"]
            row["phone_revealed"] = True
            completed_tasks.append(row)
        else:
            row["display_phone"] = mask_phone(row["contact_phone"])
            row["phone_revealed"] = False
            available_tasks.append(row)

    return render_template(
        "volunteer_dashboard.html",
        user=user,
        current_skills=current_skills,
        available_tasks=available_tasks,
        my_active_tasks=my_active_tasks,
        completed_tasks=completed_tasks,
    )


@app.route("/volunteer/toggle-availability", methods=["POST"])
@role_required("volunteer")
def volunteer_toggle_availability():
    db = get_db()
    user = get_current_user()
    new_val = 0 if user.get("is_available") else 1
    db.users.update_one({"id": user["id"]}, {"$set": {"is_available": new_val}})
    flash(f"Your volunteer availability is now set to {'Available' if new_val else 'Unavailable'}.", "success")
    return redirect(url_for("volunteer_dashboard"))


@app.route("/volunteer/update-skills", methods=["POST"])
@role_required("volunteer")
def volunteer_update_skills():
    user = get_current_user()
    allowed = {"first aid", "transport", "coordination"}
    selected = [s for s in request.form.getlist("skills") if s in allowed]
    db = get_db()
    db.users.update_one({"id": user["id"]}, {"$set": {"skills": ",".join(selected)}})
    flash("Your volunteer skills have been updated.", "success")
    return redirect(url_for("volunteer_dashboard"))


@app.route("/requests/<int:request_id>/accept", methods=["POST"])
@role_required("donor", "volunteer")
def accept_request(request_id):
    user = get_current_user()
    db = get_db()
    req = db.requests.find_one({"id": request_id})
    if not req:
        flash("That emergency request was not found.", "error")
        return redirect(url_for("dashboard_redirect"))

    if user["role"] == "donor" and not can_donate_to(user.get("blood_group"), req.get("blood_group")):
        flash(
            f"Safety check: {user.get('blood_group')} cannot donate red cells to {req.get('blood_group')}.",
            "error"
        )
        return redirect(url_for("donor_dashboard"))

    existing = db.request_responses.find_one({"request_id": request_id, "responder_id": user["id"]})
    if not existing:
        db.request_responses.insert_one({
            "id": next_id(db, "request_responses"),
            "request_id": request_id,
            "responder_id": user["id"],
            "responder_role": user["role"],
            "status": "Accepted",
            "accepted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "completed_at": None,
        })
        if req["status"] == "Open":
            db.requests.update_one({"id": request_id}, {"$set": {"status": "Accepted"}})

        role_label = f"Donor ({user.get('blood_group')})" if user["role"] == "donor" else "Volunteer"
        create_notification(
            db,
            req["requester_id"],
            request_id,
            f"{role_label} Accepted Your Request",
            f"{user['full_name']} accepted your {req['blood_group']} request at {req['hospital']}."
        )
        flash("Request accepted! The requester's contact number is now visible.", "success")
    else:
        flash("You have already accepted this request.", "info")

    return redirect(url_for("dashboard_redirect"))


@app.route("/requests/<int:request_id>/complete", methods=["POST"])
@role_required("donor", "volunteer")
def complete_request_response(request_id):
    user = get_current_user()
    db = get_db()
    resp = db.request_responses.find_one({"request_id": request_id, "responder_id": user["id"]})
    req = db.requests.find_one({"id": request_id})
    if not resp or not req:
        flash("No accepted record found for this request.", "error")
        return redirect(url_for("dashboard_redirect"))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().strftime("%Y-%m-%d")
    db.request_responses.update_one(
        {"id": resp["id"]},
        {"$set": {"status": "Completed", "completed_at": now}},
    )

    if user["role"] == "donor":
        db.donations.insert_one({
            "id": next_id(db, "donations"),
            "donor_id": user["id"],
            "request_id": request_id,
            "donation_date": today,
            "units": 1,
            "hospital": req["hospital"],
            "notes": "Completed via LifeLink emergency request",
        })
        db.users.update_one({"id": user["id"]}, {"$set": {"last_donation_date": today}})
        db.requests.update_one({"id": request_id}, {"$set": {"status": "Completed"}})

    create_notification(
        db,
        req["requester_id"],
        request_id,
        f"{user['role'].title()} Completed Response",
        f"{user['full_name']} marked the task for {req['hospital']} as completed."
    )
    flash("Marked as completed! Thank you for helping your community.", "success")
    return redirect(url_for("dashboard_redirect"))


@app.route("/requester")
@role_required("requester")
def requester_dashboard():
    user = get_current_user()
    db = get_db()
    requests_rows = list(db.requests.find({"requester_id": user["id"]}).sort("id", DESCENDING))

    my_requests = []
    for r in requests_rows:
        resp_rows = list(db.request_responses.find({"request_id": r["id"]}).sort("id", DESCENDING))
        responders = []
        for rr in resp_rows:
            u = db.users.find_one({"id": rr["responder_id"]})
            if u:
                responders.append({
                    "full_name": u["full_name"],
                    "phone": u["phone"],
                    "blood_group": u.get("blood_group"),
                    "skills": u.get("skills"),
                    "area": u.get("area"),
                    "responder_role": rr["responder_role"],
                    "status": rr["status"],
                    "accepted_at": rr.get("accepted_at"),
                    "completed_at": rr.get("completed_at"),
                })
        item = dict(r)
        item["responders"] = responders
        my_requests.append(item)

    return render_template("requester_dashboard.html", user=user, my_requests=my_requests)


@app.route("/requester/requests/<int:request_id>/complete", methods=["POST"])
@role_required("requester")
def requester_complete_request(request_id):
    user = get_current_user()
    db = get_db()
    db.requests.update_one(
        {"id": request_id, "requester_id": user["id"]},
        {"$set": {"status": "Completed"}},
    )
    flash("Request marked as fulfilled.", "success")
    return redirect(url_for("requester_dashboard"))


@app.route("/requester/requests/<int:request_id>/delete", methods=["POST"])
@role_required("requester")
def requester_delete_request(request_id):
    user = get_current_user()
    db = get_db()
    deleted = db.requests.delete_one({"id": request_id, "requester_id": user["id"]})
    if deleted.deleted_count:
        db.request_responses.delete_many({"request_id": request_id})
        db.notifications.delete_many({"request_id": request_id})
    flash("Request removed.", "info")
    return redirect(url_for("requester_dashboard"))


# ---------------------------------------------------------------------------
# Find Donors (Compatibility + List/Map) & Emergency Requests
# ---------------------------------------------------------------------------

@app.route("/find-donors")
def find_donors():
    recipient_group = (request.args.get("blood_group") or "").strip()
    area_query = (request.args.get("area") or "").strip()
    available_only = request.args.get("available_only", "1") == "1"

    query = {"role": "donor"}
    compatible_groups = []

    if recipient_group in BLOOD_GROUPS:
        compatible_groups = get_compatible_donors(recipient_group)
        query["blood_group"] = {"$in": compatible_groups}
    else:
        recipient_group = ""

    if area_query:
        query["area"] = {"$regex": re.escape(area_query), "$options": "i"}

    if available_only:
        query["is_available"] = 1

    db = get_db()
    rows = list(
        db.users.find(query).sort([("is_available", DESCENDING), ("is_verified", DESCENDING), ("full_name", 1)])
    )

    donors = []
    map_points = []
    for r in rows:
        donors.append({
            "id": r["id"],
            "full_name": r["full_name"],
            "blood_group": r.get("blood_group"),
            "area": r.get("area", ""),
            "is_available": bool(r.get("is_available")),
            "is_verified": bool(r.get("is_verified")),
            "masked_phone": mask_phone(r.get("phone")),
        })

        lat, lng = r.get("latitude"), r.get("longitude")
        if lat is None or lng is None:
            fallback = AREA_COORDS_FALLBACK.get((r.get("area") or "").strip().lower())
            if fallback:
                lat, lng = fallback
        if lat is not None and lng is not None:
            map_points.append({
                "name": r["full_name"],
                "blood_group": r.get("blood_group"),
                "area": r.get("area", ""),
                "available": bool(r.get("is_available")),
                "verified": bool(r.get("is_verified")),
                "lat": lat,
                "lng": lng,
            })

    return render_template(
        "find_donors.html",
        donors=donors,
        map_points=map_points,
        recipient_group=recipient_group,
        compatible_groups=compatible_groups,
        area_query=area_query,
        available_only=available_only,
    )


@app.route("/request-blood", methods=["GET", "POST"])
@role_required("requester", "admin")
def request_blood():
    user = get_current_user()

    if request.method == "POST":
        blood_group = (request.form.get("blood_group") or "").strip()
        hospital = (request.form.get("hospital") or "").strip()
        area = (request.form.get("area") or "").strip()
        urgency = (request.form.get("urgency") or "High").strip()
        contact_phone = (request.form.get("contact_phone") or "").strip()
        notes = (request.form.get("notes") or "").strip()

        try:
            units = max(1, min(int(request.form.get("units") or 1), 10))
        except ValueError:
            units = 1

        lat_raw = (request.form.get("latitude") or "").strip()
        lng_raw = (request.form.get("longitude") or "").strip()
        latitude, longitude = None, None
        if lat_raw and lng_raw:
            try:
                latitude, longitude = float(lat_raw), float(lng_raw)
            except ValueError:
                latitude, longitude = None, None

        if latitude is None or longitude is None:
            fallback = AREA_COORDS_FALLBACK.get(area.lower())
            if fallback:
                latitude, longitude = fallback

        errors = []
        if blood_group not in BLOOD_GROUPS:
            errors.append("Please select a valid blood group.")
        if not hospital:
            errors.append("Please enter the hospital name.")
        if not area:
            errors.append("Please enter the area or use GPS location.")
        if urgency not in ("Critical", "High", "Normal"):
            urgency = "High"
        if not is_valid_phone(contact_phone):
            errors.append("Please enter a valid 10-digit contact phone number.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("request_blood.html", user=user, form_data=request.form)

        db = get_db()
        new_req_id = next_id(db, "requests")
        db.requests.insert_one({
            "id": new_req_id,
            "requester_id": user["id"],
            "blood_group": blood_group,
            "units": units,
            "hospital": hospital,
            "area": area,
            "latitude": latitude,
            "longitude": longitude,
            "urgency": urgency,
            "contact_phone": contact_phone,
            "notes": notes,
            "status": "Open",
            "is_verified": 0,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

        compatible_groups = get_compatible_donors(blood_group)
        matching_donors = list(
            db.users.find({
                "role": "donor",
                "is_available": 1,
                "blood_group": {"$in": compatible_groups},
            })
        )
        for donor in matching_donors:
            create_notification(
                db,
                donor["id"],
                new_req_id,
                f"{urgency} {blood_group} Blood Needed",
                f"Your {donor['blood_group']} group matches a {urgency.lower()} request for {units} unit(s) at {hospital} ({area})."
            )

        available_vols = list(db.users.find({"role": "volunteer", "is_available": 1}))
        for vol in available_vols:
            create_notification(
                db,
                vol["id"],
                new_req_id,
                f"New Emergency Task ({urgency})",
                f"Support requested for {blood_group} blood request at {hospital} ({area})."
            )

        flash(
            f"Emergency request posted! Alerted {len(matching_donors)} compatible donor(s) and {len(available_vols)} volunteer(s).",
            "success"
        )
        return redirect(url_for("requester_dashboard" if user["role"] == "requester" else "admin_dashboard"))

    return render_template("request_blood.html", user=user, form_data={})


# ---------------------------------------------------------------------------
# Admin Panel (Verify users/requests, remove fake entries, live charts)
# ---------------------------------------------------------------------------

@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    db = get_db()

    stats = {
        "total_users": db.users.count_documents({"role": {"$ne": "admin"}}),
        "verified_donors": db.users.count_documents({"role": "donor", "is_verified": 1}),
        "active_requests": db.requests.count_documents({"status": {"$in": ["Open", "Accepted"]}}),
        "messages": db.contact_messages.count_documents({}),
    }

    users = list(
        db.users.find({"role": {"$ne": "admin"}}).sort([("is_verified", 1), ("id", DESCENDING)])
    )

    requesters_map = {
        u["id"]: u["full_name"] for u in db.users.find({}, {"id": 1, "full_name": 1})
    }
    requests_list = []
    for r in db.requests.find({}).sort([("is_verified", 1), ("id", DESCENDING)]):
        item = dict(r)
        item["requester_name"] = requesters_map.get(r["requester_id"], "Unknown")
        requests_list.append(item)

    messages = list(db.contact_messages.find({}).sort("id", DESCENDING).limit(20))

    # Chart 1: Donors by blood group
    donor_group_counts = {bg: 0 for bg in BLOOD_GROUPS}
    for row in db.users.aggregate([
        {"$match": {"role": "donor"}},
        {"$group": {"_id": "$blood_group", "cnt": {"$sum": 1}}},
    ]):
        if row["_id"] in donor_group_counts:
            donor_group_counts[row["_id"]] = row["cnt"]

    # Chart 2: Requests by status
    status_counts = {"Open": 0, "Accepted": 0, "Completed": 0}
    for row in db.requests.aggregate([
        {"$group": {"_id": "$status", "cnt": {"$sum": 1}}},
    ]):
        if row["_id"] in status_counts:
            status_counts[row["_id"]] = row["cnt"]

    # Chart 3: Requests by urgency
    urgency_counts = {"Critical": 0, "High": 0, "Normal": 0}
    for row in db.requests.aggregate([
        {"$group": {"_id": "$urgency", "cnt": {"$sum": 1}}},
    ]):
        if row["_id"] in urgency_counts:
            urgency_counts[row["_id"]] = row["cnt"]

    chart_data = {
        "blood_labels": list(donor_group_counts.keys()),
        "blood_values": list(donor_group_counts.values()),
        "status_labels": list(status_counts.keys()),
        "status_values": list(status_counts.values()),
        "urgency_labels": list(urgency_counts.keys()),
        "urgency_values": list(urgency_counts.values()),
    }

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        users=users,
        requests_list=requests_list,
        messages=messages,
        chart_data=chart_data,
    )


@app.route("/admin/users/<int:user_id>/toggle-verify", methods=["POST"])
@role_required("admin")
def admin_toggle_verify_user(user_id):
    db = get_db()
    target = db.users.find_one({"id": user_id})
    if target and target["role"] != "admin":
        new_val = 0 if target.get("is_verified") else 1
        db.users.update_one({"id": user_id}, {"$set": {"is_verified": new_val}})
        flash(f"{target['full_name']} marked as {'Verified' if new_val else 'Unverified'}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_user(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot delete your own admin account.", "error")
        return redirect(url_for("admin_dashboard"))
    db = get_db()
    target = db.users.find_one({"id": user_id})
    if target and target["role"] != "admin":
        db.users.delete_one({"id": user_id})
        db.donations.delete_many({"donor_id": user_id})
        db.request_responses.delete_many({"responder_id": user_id})
        db.notifications.delete_many({"user_id": user_id})
        flash(f"Removed user: {target['full_name']}.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/requests/<int:request_id>/toggle-verify", methods=["POST"])
@role_required("admin")
def admin_toggle_verify_request(request_id):
    db = get_db()
    req = db.requests.find_one({"id": request_id})
    if req:
        new_val = 0 if req.get("is_verified") else 1
        db.requests.update_one({"id": request_id}, {"$set": {"is_verified": new_val}})
        flash(f"Request at {req['hospital']} marked as {'Verified' if new_val else 'Unverified'}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/requests/<int:request_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_request(request_id):
    db = get_db()
    db.requests.delete_one({"id": request_id})
    db.request_responses.delete_many({"request_id": request_id})
    db.notifications.delete_many({"request_id": request_id})
    flash("Emergency request removed.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/messages/<int:message_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_message(message_id):
    db = get_db()
    db.contact_messages.delete_one({"id": message_id})
    flash("Contact message deleted.", "info")
    return redirect(url_for("admin_dashboard"))


# ---------------------------------------------------------------------------
# Notification API
# ---------------------------------------------------------------------------

@app.route("/api/notifications/mark-read", methods=["POST"])
@login_required
def mark_notifications_read():
    db = get_db()
    db.notifications.update_many(
        {"user_id": session["user_id"]},
        {"$set": {"is_read": 1}},
    )
    return jsonify({"ok": True, "unread": 0})


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
