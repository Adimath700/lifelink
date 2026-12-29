"""
compatibility.py
----------------
Red blood cell (RBC) compatibility rules and donor eligibility helpers
for LifeLink – Community Blood Donor and Emergency Volunteer Network.

Kept in one small file so it is easy to inspect and explain during a viva.
"""

from datetime import datetime, timedelta

# All 8 standard ABO / Rh blood groups
BLOOD_GROUPS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]

# Mapping: Recipient blood group -> list of compatible DONOR blood groups
# Rule: O- is the universal red cell donor; AB+ is the universal red cell recipient.
COMPATIBLE_DONORS = {
    "O-":  ["O-"],
    "O+":  ["O-", "O+"],
    "A-":  ["O-", "A-"],
    "A+":  ["O-", "O+", "A-", "A+"],
    "B-":  ["O-", "B-"],
    "B+":  ["O-", "O+", "B-", "B+"],
    "AB-": ["O-", "A-", "B-", "AB-"],
    "AB+": ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
}

# Reverse mapping: Donor blood group -> list of compatible RECIPIENT blood groups
COMPATIBLE_RECIPIENTS = {
    donor: [
        recipient
        for recipient, donors in COMPATIBLE_DONORS.items()
        if donor in donors
    ]
    for donor in BLOOD_GROUPS
}


def get_compatible_donors(recipient_blood_group):
    """Return the list of donor blood groups that can donate RBCs to a recipient."""
    return COMPATIBLE_DONORS.get(recipient_blood_group, [])


def get_compatible_recipients(donor_blood_group):
    """Return the list of recipient blood groups a donor can safely donate RBCs to."""
    return COMPATIBLE_RECIPIENTS.get(donor_blood_group, [])


def can_donate_to(donor_blood_group, recipient_blood_group):
    """Check if a donor with `donor_blood_group` can donate to `recipient_blood_group`."""
    return donor_blood_group in COMPATIBLE_DONORS.get(recipient_blood_group, [])


def check_donor_eligibility(age, weight_kg):
    """
    Basic registration-time screening rules:
    - Age must be between 18 and 65 (inclusive)
    - Weight must be at least 45 kg

    Returns (is_valid: bool, error_message: str | None)
    """
    try:
        age_val = int(age)
    except (TypeError, ValueError):
        return False, "Please enter a valid age (whole number)."

    try:
        weight_val = float(weight_kg)
    except (TypeError, ValueError):
        return False, "Please enter a valid weight in kg."

    if age_val < 18 or age_val > 65:
        return False, "Donors must be between 18 and 65 years old."

    if weight_val < 45:
        return False, "Donors must weigh at least 45 kg."

    return True, None


def calculate_next_eligible_date(last_donation_date, gender):
    """
    Calculate the next eligible blood donation date:
    - Men:   90 days after the last donation
    - Women: 120 days after the last donation

    Returns a dict with:
      - next_date: 'YYYY-MM-DD' string or None if never donated
      - is_eligible_now: bool
      - days_remaining: int (0 if eligible now)
      - interval_days: int (90 or 120)
    """
    interval_days = 120 if (gender or "").strip().lower() == "female" else 90

    if not last_donation_date:
        return {
            "next_date": None,
            "is_eligible_now": True,
            "days_remaining": 0,
            "interval_days": interval_days,
        }

    try:
        last_dt = datetime.strptime(last_donation_date, "%Y-%m-%d").date()
    except ValueError:
        return {
            "next_date": None,
            "is_eligible_now": True,
            "days_remaining": 0,
            "interval_days": interval_days,
        }

    next_dt = last_dt + timedelta(days=interval_days)
    today = datetime.now().date()
    days_remaining = max(0, (next_dt - today).days)

    return {
        "next_date": next_dt.strftime("%Y-%m-%d"),
        "is_eligible_now": days_remaining == 0,
        "days_remaining": days_remaining,
        "interval_days": interval_days,
    }


def mask_phone(phone):
    """
    Hide most digits of a phone number for privacy until a donor/volunteer
    explicitly accepts a request.
    Example: '9876543210' -> '••••••3210'
    """
    if not phone:
        return "Hidden until accepted"
    digits = str(phone).strip()
    if len(digits) <= 4:
        return "••••"
    return "•" * (len(digits) - 4) + digits[-4:]
