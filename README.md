# LifeLink – Community Blood Donor & Emergency Volunteer Network

A responsive, full-stack college community web application built with **HTML, CSS, vanilla JavaScript, Python Flask, MongoDB Atlas (PyMongo), and Leaflet + OpenStreetMap** (no paid API keys).

---

## Features

- **Home Page**: Live database counts (available donors, active volunteers, active requests, fulfilled requests), how it works, urgent requests preview, and emergency helpline numbers (**112**, **108 ambulance**).
- **Split-Screen Login & Register**: Role selector (Donor, Volunteer, Requester), show/hide password toggle, client & server validation, and securely hashed passwords via `werkzeug.security`.
- **Donor Dashboard**: Blood group, availability toggle, red cell compatibility badge list, donation history + **Log a Donation** form, automatic **next eligible date (90 days for men, 120 days for women)**, and compatible requests with **Accept** & **Mark Donation Complete**.
- **Volunteer Dashboard**: Editable skills (`First Aid`, `Transport`, `Coordination`), availability toggle, emergency tasks to **Accept** and **Mark Complete**, plus completed task history.
- **Requester Dashboard**: Track submitted requests, view responders who accepted (with phone numbers), mark requests fulfilled, or delete them.
- **Find Donors (List & Map View)**: Filter by patient blood group using **exact red blood cell compatibility** (`O-` donates to all, `AB+` receives from all) and area, with **Leaflet + OpenStreetMap** markers.
- **Emergency Request**: Blood group, units, hospital, urgency, contact phone, and **explicit GPS consent dialog** with manual area fallback. Automatically notifies all compatible available donors and available volunteers.
- **In-App Notifications**: Live navbar bell badge with unread count, dropdown preview, and mark-all-read endpoint.
- **Admin Panel**: Verify/unverify users and requests, remove fake entries, manage contact form messages, and view live **Chart.js** graphs (donors by blood group, requests by status, requests by urgency).
- **About & Contact**: Mission overview, red cell compatibility table, and contact form persisted to SQLite.

---

## Privacy, Safety & Eligibility Rules

1. **Red Cell Compatibility** (`compatibility.py`): Enforced on Find Donors search, Donor Dashboard matching, request acceptance, and notification dispatch.
2. **Phone Number Privacy**: Masked on public pages, search results, map popups, and unaccepted requests. Real phone numbers are returned by the backend **only after** a donor or volunteer accepts that request.
3. **Location Consent**: Displays a clear consent modal before calling `navigator.geolocation`, with full manual entry fallback if declined or unavailable.
4. **Donor Screening**: Registration checks **age 18–65** and **weight ≥ 45 kg** (frontend + backend) and displays: *"Final eligibility is decided by the blood bank."*
5. **Role Protection**: Flask decorators (`@login_required`, `@role_required`) protect every dashboard, action, and admin route.

---

## Quick Setup & Run (MongoDB Atlas)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```
*(On Windows if `pip` is not on PATH, use `py -m pip install -r requirements.txt`.)*

### 2. Connect Your Free MongoDB Atlas Cluster
1. Go to [mongodb.com/atlas](https://www.mongodb.com/atlas) and sign in (free **M0 Sandbox** tier).
2. Create a cluster and go to **Database Access** → create a database user (remember the username & password).
3. Go to **Network Access** → click **Add IP Address** → **Allow Access from Anywhere** (`0.0.0.0/0`) for local/college testing.
4. Go to **Database** → click **Connect** → **Drivers (Python)** and copy your `mongodb+srv://...` connection string.
5. Open `.env` (or copy `.env.example` to `.env`) in the `lifelink` folder and paste your real URI:
   ```env
   MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
   MONGODB_DB_NAME=lifelink
   LIFELINK_SECRET_KEY=your-secret-key
   ```

### 3. Run the App
```bash
python app.py
```
*(Or on Windows: `py app.py`)*

On first connection, `database.py` automatically creates unique indexes and seeds starter records into MongoDB if the `users` collection is empty.
- Open **http://127.0.0.1:5000** in your browser.
- Check live database status at **http://127.0.0.1:5000/api/health**.

---

## Starter Accounts (for Local Testing)

| Role | Email | Password | Notes |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@lifelink.org` | `Admin@123` | Verify users/requests, remove entries, view charts |
| **Donor (O-)** | `aarav@lifelink.org` | `Donor@123` | Universal red cell donor (Indiranagar) |
| **Donor (A+)** | `priya@lifelink.org` | `Donor@123` | Verified donor (Koramangala) |
| **Volunteer** | `ananya@lifelink.org` | `Vol@123` | Skills: first aid, coordination |
| **Requester** | `requester@lifelink.org` | `Req@123` | Has seeded emergency requests |

---

## Project Structure

```text
lifelink/
├── app.py                  # Flask server, routes, RBAC decorators, APIs
├── database.py             # SQLite schema & starter seed data
├── compatibility.py        # RBC compatibility matrix & eligibility helpers
├── requirements.txt        # Flask, Werkzeug
├── lifelink.db             # Auto-created SQLite database
├── README.md
├── static/
│   ├── css/style.css       # Mobile-first theme (#C62828, #1A237E, #FAFAFA, #2E7D32)
│   └── js/
│       ├── main.js         # Mobile menu, notification bell, flash dismiss
│       ├── auth.js         # Tabs, password toggle, donor eligibility checks
│       └── map.js          # Leaflet + OpenStreetMap & GPS consent modal
└── templates/
    ├── base.html
    ├── index.html
    ├── auth.html
    ├── donor_dashboard.html
    ├── volunteer_dashboard.html
    ├── requester_dashboard.html
    ├── find_donors.html
    ├── request_blood.html
    ├── admin_dashboard.html
    └── about.html
```

---

## Notes for College Viva / Explanation

- **Why MongoDB Atlas?** Real-time cloud document database accessible from anywhere with a free M0 tier, automatic scaling, and easy JSON-like documents in Python (`pymongo`).
- **How are readable URLs kept?** A lightweight `counters` collection assigns atomic integer IDs (`1, 2, 3...`) so routes like `/requests/1/accept` stay easy to read and debug.
- **How is security handled?** Credentials stored in `.env` (never committed, excluded in `.gitignore`), password hashing (`generate_password_hash` / `check_password_hash`), session-based role decorators, and backend phone masking.
