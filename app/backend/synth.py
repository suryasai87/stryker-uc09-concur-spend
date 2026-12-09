"""Deterministic synthetic sources for UC09 (Workday, Concur SAE / DDS / ADE, AppZen).

Everything is generated from fixed specs + a seeded RNG, so every run produces identical rows.
The deployer's email is a PARAMETER (taken at seed time from `databricks current-user me`); it is
never a literal. The deployer becomes worker 100102, "Vice President, Sales - Americas".

Scenarios that the data deliberately contains (see docs/PROJECT_DOCUMENTATION.md, "Business rules"):
  * a 5-level hierarchy (division head -> VPs -> directors -> managers -> ICs) across 7 countries / currencies,
    including a skip-level IC and a skip-level country manager;
  * an Oct-2026 reorg (director 100110 moved from the International VP to the Americas VP) and a mid-year transfer;
  * a terminated worker whose pre-termination spend must still roll up to his last manager;
  * split allocations (entry across 2 cost centres) and multi-attendee meals (no double counting);
  * HCP meals under and over the per-HCP cap, a government-official attendee;
  * a duplicate dinner, a casino merchant, a missing receipt, a personal minibar item in a hotel folio,
    an itemization that does not reconcile, a late submission, a weekend meal, a business-class fare;
  * corporate card transactions never expensed (aging), and a report pending approval for weeks.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta

SEED = 9
EXTRACT_DATE = date(2026, 12, 1)
EXTRACT_TS = datetime(2026, 12, 1, 6, 0, 0)
DEMO_DOMAIN = "stryker-demo.example"

FX = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "CAD": 0.73, "JPY": 0.0067, "AUD": 0.66, "CHF": 1.13}

COUNTRY_CCY = {"US": "USD", "CA": "CAD", "DE": "EUR", "FR": "EUR", "GB": "GBP", "JP": "JPY", "AU": "AUD"}
NATIONAL_ID_TYPE = {"US": "US-SSN", "CA": "CA-SIN", "DE": "DE-STEUER-ID", "FR": "FR-INSEE", "GB": "GB-NINO",
                    "JP": "JP-MYNUMBER", "AU": "AU-TFN"}
LEVEL_LABEL = {1: "1 - Executive", 2: "2 - Vice President", 3: "3 - Director", 4: "4 - Manager",
               5: "5 - Individual Contributor"}

# ------------------------------------------------------------------------------------------- Workday
# (worker_id, first, last, title, level, country, manager_id, cost_center_id, job_family, location)
PEOPLE = [
    ("100101", "Eleanor", "Whitcombe", "Group President, MedSurg & Neurotechnology", 1, "US", None, "CC-US-1000", "Executive Leadership", "Kalamazoo, MI"),
    ("100102", None, None, "Vice President, Sales - Americas", 2, "US", "100101", "CC-US-4100", "Sales Leadership", "Mahwah, NJ"),
    ("100103", "Matthias", "Brandt", "Vice President, International Commercial (EMEA & APAC)", 2, "DE", "100101", "CC-DE-4200", "Sales Leadership", "Freiburg"),
    ("100104", "Priya", "Raman", "Vice President, Finance & Compliance", 2, "US", "100101", "CC-US-8100", "Finance", "Kalamazoo, MI"),
    ("100105", "Daniel", "Okafor", "Director, Sales - US East", 3, "US", "100102", "CC-US-4110", "Sales Leadership", "Mahwah, NJ"),
    ("100106", "Sophie", "Tremblay", "Director, Sales - Canada", 3, "CA", "100102", "CC-CA-4130", "Sales Leadership", "Mississauga, ON"),
    ("100107", "Lukas", "Hoffmann", "Director, Sales - DACH", 3, "DE", "100103", "CC-DE-4210", "Sales Leadership", "Freiburg"),
    ("100108", "Olivia", "Bennett", "Director, Sales - UK & Ireland", 3, "GB", "100103", "CC-GB-4220", "Sales Leadership", "Newbury"),
    ("100109", "Marcus", "Ellery", "Director, Finance Compliance & T&E Audit", 3, "US", "100104", "CC-US-8100", "Finance", "Kalamazoo, MI"),
    ("100110", "Grace", "Liu", "Director, Professional & Medical Education", 3, "US", "100102", "CC-US-4600", "Medical Education", "Mahwah, NJ"),
    ("100111", "Ryan", "Castillo", "Regional Sales Manager - Northeast", 4, "US", "100105", "CC-US-4110", "Sales Management", "Boston, MA"),
    ("100112", "Hannah", "Brooks", "Regional Sales Manager - Southeast", 4, "US", "100105", "CC-US-4110", "Sales Management", "Atlanta, GA"),
    ("100113", "Etienne", "Gagnon", "Sales Manager - Ontario", 4, "CA", "100106", "CC-CA-4130", "Sales Management", "Toronto, ON"),
    ("100114", "Katharina", "Weber", "Sales Manager - Bavaria", 4, "DE", "100107", "CC-DE-4210", "Sales Management", "Munich"),
    ("100115", "James", "Whitaker", "Key Account Manager - London", 4, "GB", "100108", "CC-GB-4220", "Sales Management", "London"),
    ("100116", "Aisha", "Rahman", "Manager, Clinical Education", 4, "US", "100110", "CC-US-4600", "Medical Education", "Phoenix, AZ"),
    ("100117", "Camille", "Laurent", "Sales Manager - France", 4, "FR", "100107", "CC-FR-4230", "Sales Management", "Pusignan"),
    ("100118", "Kenji", "Watanabe", "Country Manager - Japan", 4, "JP", "100103", "CC-JP-4300", "Sales Management", "Tokyo"),
    ("100119", "Tyler", "Morgan", "Sales Representative, Joint Replacement", 5, "US", "100111", "CC-US-4110", "Sales", "Boston, MA"),
    ("100120", "Jessica", "Nguyen", "Sales Representative, Trauma", 5, "US", "100111", "CC-US-4110", "Sales", "Providence, RI"),
    ("100121", "Brandon", "Hayes", "Sales Representative, Spine", 5, "US", "100112", "CC-US-4110", "Sales", "Memphis, TN"),
    ("100122", "Maria", "Gonzalez", "Clinical Specialist, Mako", 5, "US", "100112", "CC-US-4110", "Clinical", "Miami, FL"),
    ("100123", "Liam", "Fraser", "Sales Representative, Ontario", 5, "CA", "100113", "CC-CA-4130", "Sales", "Ottawa, ON"),
    ("100124", "Felix", "Becker", "Sales Representative, Instruments", 5, "DE", "100114", "CC-DE-4210", "Sales", "Nuremberg"),
    ("100125", "Anna", "Schmidt", "Clinical Application Specialist", 5, "DE", "100114", "CC-DE-4210", "Clinical", "Munich"),
    ("100126", "Charlotte", "Evans", "Account Executive, NHS Trusts", 5, "GB", "100115", "CC-GB-4220", "Sales", "Manchester"),
    ("100127", "Noah", "Patel", "Clinical Educator", 5, "US", "100116", "CC-US-4600", "Medical Education", "Phoenix, AZ"),
    ("100128", "Julien", "Martin", "Sales Representative, Neurovascular", 5, "FR", "100117", "CC-FR-4230", "Sales", "Lyon"),
    ("100129", "Samantha", "Reed", "Compliance Analyst, T&E Audit", 5, "US", "100109", "CC-US-8100", "Finance", "Kalamazoo, MI"),
    ("100130", "Oliver", "Grant", "Account Executive, Private Hospitals", 5, "GB", "100115", "CC-GB-4220", "Sales", "London"),
    ("100131", "Mia", "Thompson", "Sales Representative, Endoscopy", 5, "AU", "100118", "CC-AU-4310", "Sales", "Sydney"),
]
DEPLOYER_WORKER_ID = "100102"
DIVISION_HEAD_ID = "100101"
COMPLIANCE_DIRECTOR_ID = "100109"
TERMINATED = {"100130": date(2026, 10, 15)}
REORG = {"100110": ("100103", date(2026, 10, 1))}      # previous manager, effective date of the new line
TRANSFER = {"100122": ("100111", date(2026, 8, 15))}  # previous manager, effective date

ORG_NAMES = {
    "100101": ("MedSurg & Neurotechnology", "MSN", "Global"),
    "100102": ("Sales - Americas", "AMER", "Americas"),
    "100103": ("International Commercial (EMEA & APAC)", "INTL", "EMEA & APAC"),
    "100104": ("Finance & Compliance", "FIN", "Global"),
    "100105": ("Sales - US East", "USE", "Americas"),
    "100106": ("Sales - Canada", "CAN", "Americas"),
    "100107": ("Sales - DACH & France", "DACH", "EMEA"),
    "100108": ("Sales - UK & Ireland", "UKI", "EMEA"),
    "100109": ("Finance Compliance & T&E Audit", "FCA", "Global"),
    "100110": ("Professional & Medical Education", "PME", "Global"),
    "100111": ("Northeast Region", "NE", "Americas"),
    "100112": ("Southeast Region", "SE", "Americas"),
    "100113": ("Ontario", "ONT", "Americas"),
    "100114": ("Bavaria", "BAV", "EMEA"),
    "100115": ("London Key Accounts", "LON", "EMEA"),
    "100116": ("Clinical Education", "CLED", "Global"),
    "100117": ("France", "FRA", "EMEA"),
    "100118": ("Japan", "JPN", "APAC"),
}

COST_CENTERS = [
    ("CC-US-1000", "US1000", "MedSurg Division Office", "US01", "Stryker Corporation", "US", "Operations", "100101"),
    ("CC-US-4100", "US4100", "Sales Americas Leadership", "US01", "Stryker Corporation", "US", "Sales", "100102"),
    ("CC-US-4110", "US4110", "Sales US East", "US01", "Stryker Corporation", "US", "Sales", "100105"),
    ("CC-US-4600", "US4600", "Professional & Medical Education", "US01", "Stryker Corporation", "US", "Medical Education", "100110"),
    ("CC-US-8100", "US8100", "Finance & Compliance", "US01", "Stryker Corporation", "US", "Finance", "100104"),
    ("CC-CA-4130", "CA4130", "Sales Canada", "CA01", "Stryker Canada ULC", "CA", "Sales", "100106"),
    ("CC-DE-4200", "DE4200", "International Commercial", "DE01", "Stryker GmbH", "DE", "Sales", "100103"),
    ("CC-DE-4210", "DE4210", "Sales DACH", "DE01", "Stryker GmbH", "DE", "Sales", "100107"),
    ("CC-FR-4230", "FR4230", "Sales France", "FR01", "Stryker France SAS", "FR", "Sales", "100117"),
    ("CC-GB-4220", "GB4220", "Sales UK & Ireland", "GB01", "Stryker UK Ltd", "GB", "Sales", "100108"),
    ("CC-JP-4300", "JP4300", "Japan Commercial", "JP01", "Nihon Stryker KK", "JP", "Sales", "100118"),
    ("CC-AU-4310", "AU4310", "ANZ Commercial", "AU01", "Stryker Australia Pty", "AU", "Sales", "100118"),
]

POLICY = [
    # code, name, category, gl, receipt_over_usd, per_attendee_cap_usd, hcp_reportable
    ("AIRFR", "Airfare", "Travel", "6410", 0, None, False),
    ("LODNG", "Hotel", "Lodging", "6420", 0, None, False),
    ("CARRT", "Car Rental", "Ground Transport", "6440", 25, None, False),
    ("TAXI", "Taxi / Rail / Rideshare", "Ground Transport", "6445", 75, None, False),
    ("MILEG", "Personal Car Mileage", "Ground Transport", "6450", None, None, False),
    ("BUSML", "Business Meal - Employees / Guests", "Meals & Entertainment", "6430", 25, 150, False),
    ("HCPML", "Business Meal - HCP Attendees", "HCP Interaction", "6435", 0, 125, True),
    ("HCPED", "HCP Education / Training Event", "HCP Interaction", "6436", 0, None, True),
    ("CONFR", "Conference / Registration Fees", "Training & Events", "6470", 0, None, False),
    ("MEALS", "Individual Meals (Travel)", "Meals & Entertainment", "6431", 25, None, False),
]
POLICY_BY_CODE = {p[0]: p for p in POLICY}

# -------------------------------------------------------------------------------------------- Concur
# Report spec: (employee_id, name, purpose, start_date, submit_offset_days, approval_code, entries)
# Entry spec: dict(type, d (day offset from start), vendor, city, ctry, amt, ccy, pay, receipt, ...)
#   attendees: list of (type, n) incl. the employee; nights: hotel nights; split: (cc_id, pct) second allocation
#   personal: personal itemized amount; mismatch: amount the itemizations are short by
#   az: (risk_score, flags, action, recovery_usd, details) for AppZen (default: low risk, APPROVE)
R = []


def _r(emp, name, purpose, start, submit_after, status, entries):
    R.append((emp, name, purpose, start, submit_after, status, entries))


D = date
_r("100101", "AAOS Leadership Summit - Chicago", "Division leadership summit", D(2026, 11, 3), 9, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="United Airlines", city="Chicago", ctry="US", amt=612.40, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=2, vendor="The Langham Chicago", city="Chicago", ctry="US", amt=1287.00, ccy="USD", pay="IBCP", nights=3),
    dict(type="BUSML", d=1, vendor="RPM Steak", city="Chicago", ctry="US", amt=684.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 5)], split=("CC-US-4100", 50)),
    dict(type="TAXI", d=3, vendor="Uber", city="Chicago", ctry="US", amt=58.20, ccy="USD", pay="IBCP"),
])
_r("100102", "Q4 Americas Sales Kickoff - Dallas", "Regional sales kickoff", D(2026, 10, 6), 6, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="American Airlines", city="Dallas", ctry="US", amt=488.90, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=2, vendor="Omni Dallas Hotel", city="Dallas", ctry="US", amt=876.00, ccy="USD", pay="IBCP", nights=3),
    dict(type="BUSML", d=1, vendor="Pappas Bros. Steakhouse", city="Dallas", ctry="US", amt=540.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 4)], split=("CC-US-4110", 50)),
    dict(type="CARRT", d=2, vendor="Hertz", city="Dallas", ctry="US", amt=214.75, ccy="USD", pay="IBCP"),
])
_r("100102", "Customer visits - NYU Langone & HSS", "Executive customer visits", D(2026, 11, 10), 5, "A_PEND", [
    dict(type="TAXI", d=0, vendor="Curb Taxi", city="New York", ctry="US", amt=46.10, ccy="USD", pay="CASH", receipt="Receipt Image Attached"),
    dict(type="HCPML", d=0, vendor="Marea", city="New York", ctry="US", amt=318.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 2)]),
    dict(type="MEALS", d=1, vendor="Pret A Manger", city="New York", ctry="US", amt=21.40, ccy="USD", pay="CASH", receipt="Not Required"),
])
_r("100103", "EMEA Leadership Offsite - Amsterdam", "International leadership offsite", D(2026, 9, 14), 7, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="Lufthansa (Business)", city="Amsterdam", ctry="NL", amt=1840.00, ccy="EUR", pay="IBCP",
         az=(71, ["OUT_OF_POLICY"], "REVIEW", 0, "Business-class fare on a sub-3h flight; policy requires economy")),
    dict(type="LODNG", d=2, vendor="Hotel Okura Amsterdam", city="Amsterdam", ctry="NL", amt=965.00, ccy="EUR", pay="IBCP", nights=2),
    dict(type="BUSML", d=1, vendor="Restaurant Bougainville", city="Amsterdam", ctry="NL", amt=720.00, ccy="EUR", pay="IBCP",
         attendees=[("EMPLOYEE", 6)]),
])
_r("100104", "Audit Committee prep - New York", "Quarterly audit committee preparation", D(2026, 10, 19), 4, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="Delta Air Lines", city="New York", ctry="US", amt=402.30, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Lotte New York Palace", city="New York", ctry="US", amt=698.00, ccy="USD", pay="IBCP", nights=2),
    dict(type="TAXI", d=2, vendor="Lyft", city="New York", ctry="US", amt=61.85, ccy="USD", pay="IBCP"),
])
_r("100105", "Northeast IDN business reviews", "Hospital IDN quarterly reviews", D(2026, 8, 11), 8, "A_APPR", [
    dict(type="CARRT", d=0, vendor="Enterprise", city="Hartford", ctry="US", amt=286.40, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Hilton Hartford", city="Hartford", ctry="US", amt=412.00, ccy="USD", pay="IBCP", nights=2),
    dict(type="HCPML", d=1, vendor="Max Downtown", city="Hartford", ctry="US", amt=410.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 3)], split=("CC-US-4600", 40)),
    dict(type="MILEG", d=2, vendor="Personal vehicle", city="Hartford", ctry="US", amt=96.12, ccy="USD", pay="CASH", km=240.0, receipt="Not Required"),
])
_r("100106", "Canadian Orthopaedic Forum - Toronto", "Conference attendance", D(2026, 9, 21), 6, "A_APPR", [
    dict(type="CONFR", d=0, vendor="Canadian Orthopaedic Association", city="Toronto", ctry="CA", amt=895.00, ccy="CAD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Fairmont Royal York", city="Toronto", ctry="CA", amt=1140.00, ccy="CAD", pay="IBCP", nights=3),
    dict(type="BUSML", d=1, vendor="Canoe Restaurant", city="Toronto", ctry="CA", amt=486.00, ccy="CAD", pay="IBCP",
         attendees=[("EMPLOYEE", 3), ("BUSGUEST", 1)]),
])
_r("100107", "DACH Klinik-Besuche Oktober", "Hospital visits Baden-Wuerttemberg", D(2026, 10, 12), 5, "A_APPR", [
    dict(type="CARRT", d=0, vendor="Sixt", city="Stuttgart", ctry="DE", amt=318.00, ccy="EUR", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Hotel Am Schlossgarten", city="Stuttgart", ctry="DE", amt=612.00, ccy="EUR", pay="IBCP", nights=2,
         personal=46.00, az=(58, ["PERSONAL_ITEM"], "RECOVER", 49.68, "Hotel folio contains a minibar charge itemized as personal but claimed")),
    dict(type="HCPML", d=1, vendor="Restaurant Speisemeisterei", city="Stuttgart", ctry="DE", amt=236.00, ccy="EUR", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 2)]),
])
_r("100108", "NHS Supply Chain tender meetings", "Framework tender meetings", D(2026, 11, 2), 6, "A_PROC", [
    dict(type="TAXI", d=0, vendor="GWR Rail", city="London", ctry="GB", amt=148.50, ccy="GBP", pay="IBCP"),
    dict(type="LODNG", d=0, vendor="The Hoxton Holborn", city="London", ctry="GB", amt=389.00, ccy="GBP", pay="IBCP", nights=2),
    dict(type="BUSML", d=1, vendor="Dishoom Covent Garden", city="London", ctry="GB", amt=212.00, ccy="GBP", pay="IBCP",
         attendees=[("EMPLOYEE", 2), ("BUSGUEST", 2)]),
])
_r("100109", "T&E audit sampling - Mahwah", "Quarterly T&E audit sampling", D(2026, 8, 24), 5, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="Delta Air Lines", city="Newark", ctry="US", amt=356.20, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Sheraton Mahwah", city="Mahwah", ctry="US", amt=498.00, ccy="USD", pay="IBCP", nights=3),
])
_r("100110", "Mako Total Knee course - Fort Lauderdale", "HCP surgeon education course", D(2026, 9, 8), 10, "A_APPR", [
    dict(type="HCPED", d=0, vendor="Stryker Education Center Venue", city="Fort Lauderdale", ctry="US", amt=4200.00, ccy="USD", pay="CBCP",
         receipt="Receipt Image Attached", split=("CC-US-4110", 40)),
    dict(type="LODNG", d=1, vendor="Hyatt Regency Pier Sixty-Six", city="Fort Lauderdale", ctry="US", amt=724.00, ccy="USD", pay="IBCP", nights=2),
    dict(type="HCPML", d=1, vendor="Steak 954", city="Fort Lauderdale", ctry="US", amt=660.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 5)], split=("CC-US-4110", 50)),
])
_r("100110", "Cadaver lab - Orlando", "Hands-on HCP training lab", D(2026, 11, 16), 3, "A_PEND", [
    dict(type="HCPED", d=0, vendor="Orlando Bioskills Lab", city="Orlando", ctry="US", amt=3150.00, ccy="USD", pay="CBCP",
         receipt="Receipt Image Attached"),
    dict(type="AIRFR", d=0, vendor="JetBlue", city="Orlando", ctry="US", amt=318.40, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Rosen Centre Hotel", city="Orlando", ctry="US", amt=402.00, ccy="USD", pay="IBCP", nights=2),
])
_r("100111", "Northeast territory ride-alongs", "Field coaching ride-alongs", D(2026, 10, 5), 7, "A_APPR", [
    dict(type="MILEG", d=0, vendor="Personal vehicle", city="Worcester", ctry="US", amt=168.20, ccy="USD", pay="CASH", km=420.0, receipt="Not Required"),
    dict(type="BUSML", d=1, vendor="The Capital Grille", city="Boston", ctry="US", amt=312.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 3)]),
    dict(type="LODNG", d=1, vendor="Courtyard Worcester", city="Worcester", ctry="US", amt=189.00, ccy="USD", pay="IBCP", nights=1),
])
_r("100112", "Southeast surgeon dinners", "Surgeon advisory dinners", D(2026, 11, 3), 4, "A_APPR", [
    dict(type="HCPML", d=0, vendor="Bones Restaurant", city="Atlanta", ctry="US", amt=720.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 4)],
         az=(88, ["HCP_CAP_EXCEEDED", "OUT_OF_POLICY"], "RECOVER", 95.00, "USD 144 per attendee vs USD 125 HCP meal cap (5 attendees incl. 4 HCPs)")),
    dict(type="TAXI", d=0, vendor="Uber", city="Atlanta", ctry="US", amt=38.70, ccy="USD", pay="IBCP"),
])
_r("100113", "Ontario hospital visits", "Territory hospital visits", D(2026, 9, 14), 6, "A_APPR", [
    dict(type="MILEG", d=0, vendor="Personal vehicle", city="London ON", ctry="CA", amt=212.40, ccy="CAD", pay="CASH", km=360.0, receipt="Not Required"),
    dict(type="BUSML", d=1, vendor="The Keg Steakhouse", city="London ON", ctry="CA", amt=268.00, ccy="CAD", pay="IBCP",
         attendees=[("EMPLOYEE", 2), ("BUSGUEST", 1)]),
])
_r("100114", "Bavaria OR in-services", "Operating room in-service training", D(2026, 10, 19), 5, "A_APPR", [
    dict(type="TAXI", d=0, vendor="Isar Funk Taxi", city="Munich", ctry="DE", amt=95.00, ccy="EUR", pay="CASH", receipt="Missing - Affidavit",
         az=(64, ["MISSING_RECEIPT"], "REVIEW", 0, "Cash taxi above the EUR 70 receipt threshold with an affidavit instead of a receipt")),
    dict(type="LODNG", d=1, vendor="Hotel Bayerischer Hof", city="Munich", ctry="DE", amt=468.00, ccy="EUR", pay="IBCP", nights=2),
    dict(type="MEALS", d=1, vendor="Augustiner Klosterwirt", city="Munich", ctry="DE", amt=38.50, ccy="EUR", pay="IBCP"),
])
_r("100115", "London key accounts - Q4", "Key account entertainment", D(2026, 11, 9), 3, "A_PEND", [
    dict(type="BUSML", d=0, vendor="The Velvet Lounge & Casino", city="London", ctry="GB", amt=486.00, ccy="GBP", pay="IBCP", mcc="7995",
         attendees=[("EMPLOYEE", 1), ("BUSGUEST", 2)],
         az=(95, ["SUSPICIOUS_MERCHANT", "OUT_OF_POLICY"], "RECOVER", 617.22, "Merchant category 7995 (betting / casino) is prohibited")),
    dict(type="TAXI", d=0, vendor="Addison Lee", city="London", ctry="GB", amt=54.00, ccy="GBP", pay="IBCP"),
])
_r("100116", "Clinical education roadshow - Phoenix", "Clinical education roadshow", D(2026, 8, 17), 7, "A_APPR", [
    dict(type="AIRFR", d=0, vendor="Southwest Airlines", city="Phoenix", ctry="US", amt=284.60, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=1, vendor="Arizona Biltmore", city="Phoenix", ctry="US", amt=816.00, ccy="USD", pay="IBCP", nights=3, mismatch=112.00,
         az=(61, ["AMOUNT_MISMATCH"], "REVIEW", 0, "Hotel itemizations total USD 704.00 against a USD 816.00 entry")),
    dict(type="CARRT", d=1, vendor="National Car Rental", city="Phoenix", ctry="US", amt=241.30, ccy="USD", pay="IBCP"),
])
_r("100117", "Appels d'offres hospitaliers - Lyon", "Hospital tender meetings", D(2026, 10, 13), 6, "A_APPR", [
    dict(type="TAXI", d=0, vendor="SNCF", city="Lyon", ctry="FR", amt=128.00, ccy="EUR", pay="IBCP"),
    dict(type="LODNG", d=0, vendor="Villa Florentine", city="Lyon", ctry="FR", amt=396.00, ccy="EUR", pay="IBCP", nights=2),
    dict(type="HCPML", d=1, vendor="Brasserie Georges", city="Lyon", ctry="FR", amt=264.00, ccy="EUR", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 1), ("GOVOFF", 1)],
         az=(66, ["GOVERNMENT_OFFICIAL"], "REVIEW", 0, "Attendee is a public-hospital procurement official (anti-bribery review)")),
])
_r("100118", "Distributor meetings - Osaka", "Distributor business review", D(2026, 11, 9), 5, "A_APPR", [
    dict(type="TAXI", d=0, vendor="JR Central Shinkansen", city="Osaka", ctry="JP", amt=29440, ccy="JPY", pay="IBCP"),
    dict(type="BUSML", d=0, vendor="Kitcho Arashiyama", city="Osaka", ctry="JP", amt=86000, ccy="JPY", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("BUSGUEST", 3)]),
    dict(type="LODNG", d=0, vendor="Conrad Osaka", city="Osaka", ctry="JP", amt=72000, ccy="JPY", pay="IBCP", nights=2),
])
_r("100119", "Mako case coverage - Boston", "Surgical case coverage", D(2026, 9, 21), 6, "A_APPR", [
    dict(type="LODNG", d=0, vendor="Hampton Inn Boston", city="Boston", ctry="US", amt=356.00, ccy="USD", pay="IBCP", nights=2),
    dict(type="MEALS", d=1, vendor="Legal Sea Foods", city="Boston", ctry="US", amt=68.40, ccy="USD", pay="IBCP"),
    dict(type="MILEG", d=1, vendor="Personal vehicle", city="Boston", ctry="US", amt=74.80, ccy="USD", pay="CASH", km=187.0, receipt="Not Required"),
])
_r("100119", "Mako case coverage - Hartford", "Surgical case coverage", D(2026, 11, 7), 4, "A_PEND", [
    dict(type="MEALS", d=-46, vendor="Legal Sea Foods", city="Boston", ctry="US", amt=68.40, ccy="USD", pay="CASH", receipt="Receipt Image Attached",
         az=(92, ["DUPLICATE_EXPENSE"], "RECOVER", 68.40, "Same vendor, date and amount as entry on report 'Mako case coverage - Boston'")),
    dict(type="MEALS", d=0, vendor="Max's Oyster Bar", city="Hartford", ctry="US", amt=96.20, ccy="USD", pay="IBCP",
         az=(48, ["WEEKEND_TRANSACTION"], "REVIEW", 0, "Individual meal on a Saturday with no travel on the report that day")),
    dict(type="LODNG", d=0, vendor="Marriott Hartford Downtown", city="Hartford", ctry="US", amt=229.00, ccy="USD", pay="IBCP", nights=1),
])
_r("100120", "Trauma call coverage - summer", "On-call trauma case coverage", D(2026, 7, 6), 96, "A_APPR", [
    dict(type="MILEG", d=0, vendor="Personal vehicle", city="Providence", ctry="US", amt=118.80, ccy="USD", pay="CASH", km=297.0, receipt="Not Required",
         az=(52, ["LATE_SUBMISSION"], "REVIEW", 0, "Submitted 96 days after the transaction (policy: 60 days)")),
    dict(type="BUSML", d=2, vendor="Al Forno", city="Providence", ctry="US", amt=188.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 2)],
         az=(50, ["LATE_SUBMISSION"], "REVIEW", 0, "Submitted 94 days after the transaction (policy: 60 days)")),
])
_r("100121", "Spine surgeon training - Memphis", "Surgeon training support", D(2026, 11, 2), 3, "A_PEND", [
    dict(type="AIRFR", d=0, vendor="Delta Air Lines", city="Memphis", ctry="US", amt=298.20, ccy="USD", pay="IBCP"),
    dict(type="LODNG", d=0, vendor="The Peabody Memphis", city="Memphis", ctry="US", amt=338.00, ccy="USD", pay="IBCP", nights=2),
    dict(type="HCPML", d=1, vendor="Folk's Folly Prime Steak", city="Memphis", ctry="US", amt=342.00, ccy="USD", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("HCP", 2)], split=("CC-US-4600", 50)),
])
_r("100123", "Ottawa OR coverage", "Operating room case coverage", D(2026, 10, 19), 8, "A_APPR", [
    dict(type="MILEG", d=0, vendor="Personal vehicle", city="Ottawa", ctry="CA", amt=96.60, ccy="CAD", pay="CASH", km=161.0, receipt="Not Required"),
    dict(type="MEALS", d=0, vendor="Tim Hortons", city="Ottawa", ctry="CA", amt=18.45, ccy="CAD", pay="CASH", receipt="Not Required"),
])
_r("100124", "MEDICA - Duesseldorf", "Trade fair booth duty", D(2026, 11, 16), 4, "A_RESU", [
    dict(type="CONFR", d=0, vendor="Messe Duesseldorf GmbH", city="Duesseldorf", ctry="DE", amt=640.00, ccy="EUR", pay="IBCP", split=("CC-DE-4200", 50)),
    dict(type="LODNG", d=0, vendor="Hyatt Regency Duesseldorf", city="Duesseldorf", ctry="DE", amt=1180.00, ccy="EUR", pay="IBCP", nights=4,
         az=(55, ["OUT_OF_POLICY"], "REVIEW", 0, "Nightly rate EUR 295 above the EUR 220 trade-fair city cap")),
    dict(type="TAXI", d=0, vendor="Deutsche Bahn", city="Duesseldorf", ctry="DE", amt=139.90, ccy="EUR", pay="IBCP"),
])
_r("100126", "NHS trust visits - Manchester", "NHS trust account visits", D(2026, 9, 7), 6, "A_APPR", [
    dict(type="TAXI", d=0, vendor="Avanti West Coast", city="Manchester", ctry="GB", amt=96.40, ccy="GBP", pay="IBCP"),
    dict(type="BUSML", d=0, vendor="Hawksmoor Manchester", city="Manchester", ctry="GB", amt=164.00, ccy="GBP", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("BUSGUEST", 1)]),
])
_r("100130", "Private hospital visits - London", "Private hospital account visits", D(2026, 9, 14), 5, "A_APPR", [
    dict(type="TAXI", d=0, vendor="Addison Lee", city="London", ctry="GB", amt=72.00, ccy="GBP", pay="IBCP"),
    dict(type="LODNG", d=0, vendor="Premier Inn London City", city="London", ctry="GB", amt=238.00, ccy="GBP", pay="IBCP", nights=2),
    dict(type="BUSML", d=1, vendor="Gaucho Smithfield", city="London", ctry="GB", amt=246.00, ccy="GBP", pay="IBCP",
         attendees=[("EMPLOYEE", 1), ("BUSGUEST", 2)], split=("CC-GB-4220", 50)),
])

# Corporate card transactions never assigned to an expense entry (DDS): (employee, date, merchant, mcc, city, ctry, amt, ccy, status)
UNEXPENSED_CARD = [
    ("100122", D(2026, 8, 19), "Delta Air Lines", "3058", "Miami", "US", 412.60, "USD", "Unassigned"),
    ("100122", D(2026, 8, 21), "Marriott Miami Biscayne", "3509", "Miami", "US", 598.00, "USD", "Unassigned"),
    ("100122", D(2026, 9, 30), "Shell Oil 57442", "5541", "Miami", "US", 64.20, "USD", "Unassigned"),
    ("100131", D(2026, 10, 7), "Qantas Airways", "3136", "Melbourne", "AU", 486.00, "AUD", "Unassigned"),
    ("100131", D(2026, 10, 8), "Crown Promenade Melbourne", "3504", "Melbourne", "AU", 612.00, "AUD", "Unassigned"),
    ("100128", D(2026, 11, 4), "Air France", "3007", "Paris", "FR", 286.00, "EUR", "Unassigned"),
    ("100128", D(2026, 11, 5), "Novotel Paris Gare de Lyon", "3501", "Paris", "FR", 214.00, "EUR", "Unassigned"),
    ("100125", D(2026, 11, 18), "Lufthansa", "3008", "Hamburg", "DE", 318.40, "EUR", "Unassigned"),
    ("100127", D(2026, 11, 20), "Southwest Airlines", "3066", "Phoenix", "US", 246.80, "USD", "Unassigned"),
    ("100120", D(2026, 10, 2), "Apple Store Boston", "5732", "Boston", "US", 1299.00, "USD", "Disputed"),
    ("100129", D(2026, 11, 24), "Amtrak", "4112", "Kalamazoo", "US", 88.00, "USD", "Unassigned"),
    ("100102", D(2026, 11, 25), "Hudson News JFK", "5994", "New York", "US", 24.60, "USD", "Unassigned"),
]

FIRST_NAMES_HCP = ["Robert", "Linda", "Ahmed", "Yuki", "Elena", "Thomas", "Sarah", "Victor", "Ingrid", "Paolo",
                   "Fatima", "George", "Helen", "Marco", "Nadia", "Simon", "Claire", "Javier", "Anke", "Peter"]
LAST_NAMES_HCP = ["Hartley", "Moreno", "Sato", "Kowalski", "Fischer", "Dubois", "Novak", "Okonkwo", "Bianchi",
                  "Lindgren", "Haddad", "Reyes", "MacLeod", "Vogel", "Petrov", "Ashworth", "Leclerc", "Ortega"]
HOSPITALS = {"US": ["Hospital for Special Surgery", "NYU Langone Orthopedics", "Emory University Hospital", "Hartford HealthCare",
                    "Cleveland Clinic Florida", "Methodist Le Bonheur", "Mayo Clinic Arizona"],
             "DE": ["Klinikum Stuttgart", "Universitaetsklinikum Tuebingen"], "FR": ["Hospices Civils de Lyon"],
             "GB": ["Guy's and St Thomas'"], "CA": ["Sunnybrook"], "JP": ["Osaka University Hospital"]}
SPECIALTIES = ["Orthopaedic Surgery", "Spine Surgery", "Neurosurgery", "Trauma Surgery", "Sports Medicine"]
GUEST_COMPANIES = ["Northwell GPO", "Vizient", "NHS Supply Chain", "Medline Distribution", "Paul Hartmann AG",
                   "Mitsui Medical Distributors", "HealthTrust", "Spire Healthcare"]
STREETS = ["Maple Avenue", "Kingsley Road", "Lindenstrasse", "Rue des Lilas", "High Street", "Sakura-dori", "Harbour Street",
           "Oak Ridge Drive", "Birchwood Lane", "Elm Court"]

APPROVAL = {"A_APPR": ("Approved", "Paid"), "A_PEND": ("Pending Approval", "Not Paid"),
            "A_PROC": ("Approved - In Accounting Review", "Processing Payment"), "A_RESU": ("Sent Back to Employee", "Not Paid")}
PAY_TYPE = {"CASH": "Cash", "IBCP": "Corporate Card - Individual Bill", "CBCP": "Company Paid"}
MCC_BY_TYPE = {"AIRFR": "3000", "LODNG": "7011", "CARRT": "7512", "TAXI": "4121", "BUSML": "5812", "HCPML": "5812",
               "HCPED": "8299", "CONFR": "7399", "MEALS": "5814", "MILEG": "0000"}


def _hex(*parts: str, n: int = 32) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:n].upper()


def _money(x: float, ccy: str) -> float:
    return float(round(x)) if ccy == "JPY" else round(x + 1e-9, 2)


def names_from_email(email: str) -> tuple[str, str]:
    local = email.split("@", 1)[0]
    bits = [b for b in local.replace("_", ".").replace("-", ".").split(".") if b]
    if not bits:
        return ("Demo", "Leader")
    first = bits[0].capitalize()
    last = " ".join(b.capitalize() for b in bits[1:]) or "Leader"
    return first, last


@dataclass
class Bundle:
    tables: dict[str, list[dict]]
    deployer_email: str


def _national_id(rng: random.Random, ctry: str) -> str:
    d = lambda n: "".join(str(rng.randint(0, 9)) for _ in range(n))  # noqa: E731
    if ctry == "US":
        return f"9{d(2)}-{d(2)}-{d(4)}"
    if ctry == "CA":
        return f"9{d(2)} {d(3)} {d(3)}"
    if ctry == "GB":
        return f"QQ {d(2)} {d(2)} {d(2)} C"
    if ctry == "FR":
        return f"{rng.randint(1, 2)}{d(14)}"
    if ctry == "JP":
        return d(12)
    if ctry == "AU":
        return f"{d(3)} {d(3)} {d(3)}"
    return d(11)


def _bank(rng: random.Random, ctry: str) -> str:
    d = lambda n: "".join(str(rng.randint(0, 9)) for _ in range(n))  # noqa: E731
    if ctry == "US":
        return f"US-021000021-{d(10)}"
    if ctry == "CA":
        return f"CA-00{d(3)}-{d(5)}-{d(7)}"
    if ctry == "JP":
        return f"JP-0005-{d(3)}-{d(7)}"
    if ctry == "AU":
        return f"AU-BSB{d(6)}-{d(9)}"
    prefix = {"DE": "DE89 3704 0044", "FR": "FR76 3000 6000", "GB": "GB29 NWBK 6016"}[ctry]
    return f"{prefix} {d(4)} {d(4)} {d(2)}"


def generate(deployer_email: str) -> Bundle:
    if not deployer_email or "@" not in deployer_email:
        raise ValueError("deployer_email must be the deployer's email (from `databricks current-user me`)")
    deployer_email = deployer_email.strip().lower()
    rng = random.Random(SEED)
    T: dict[str, list[dict]] = {}

    # ---------------- Workday workers
    dep_first, dep_last = names_from_email(deployer_email)
    people = {}
    workers = []
    for (wid, first, last, title, level, ctry, mgr, cc, fam, loc) in PEOPLE:
        if wid == DEPLOYER_WORKER_ID:
            first, last = dep_first, dep_last
            email = deployer_email
        else:
            email = f"{first.lower()}.{last.lower().replace(' ', '')}@{DEMO_DOMAIN}"
        people[wid] = dict(first=first, last=last, title=title, level=level, ctry=ctry, mgr=mgr, cc=cc, email=email)
        org_owner = wid if wid in ORG_NAMES else mgr
        hire = date(rng.randint(2008, 2023), rng.randint(1, 12), rng.randint(1, 28))
        workers.append(dict(
            worker_id=wid,
            workday_wid=_hex("wid", wid),
            legal_first_name=first,
            legal_last_name=last,
            preferred_name=f"{first} {last}",
            work_email=email,
            personal_email=f"{first.lower()}{rng.randint(10, 99)}@mail.{DEMO_DOMAIN}",
            national_id=_national_id(rng, ctry),
            national_id_type=NATIONAL_ID_TYPE[ctry],
            date_of_birth=date(rng.randint(1964, 1998), rng.randint(1, 12), rng.randint(1, 28)),
            home_address_line=f"{rng.randint(2, 980)} {rng.choice(STREETS)}",
            home_city=loc.split(",")[0],
            home_postal_code=f"{rng.randint(10000, 99999)}",
            mobile_phone=f"+{ {'US': 1, 'CA': 1, 'DE': 49, 'FR': 33, 'GB': 44, 'JP': 81, 'AU': 61}[ctry] } 555 {rng.randint(100, 999)} {rng.randint(1000, 9999)}",
            bank_account_iban=_bank(rng, ctry),
            job_title=title,
            management_level=LEVEL_LABEL[level],
            job_family=fam,
            location=loc,
            country_code=ctry,
            hire_date=hire,
            termination_date=TERMINATED.get(wid),
            worker_status="Terminated" if wid in TERMINATED else "Active",
            supervisory_org_id=f"SUP-{org_owner}",
            cost_center_id=cc,
            pay_currency=COUNTRY_CCY[ctry],
            extract_ts=EXTRACT_TS,
        ))
    T["bronze_workday_worker"] = workers

    orgs = []
    for owner, (oname, code, region) in ORG_NAMES.items():
        parent_mgr = people[owner]["mgr"]
        if owner in REORG:
            parent_mgr = people[owner]["mgr"]
        parent = None
        if parent_mgr:
            parent = f"SUP-{parent_mgr}" if parent_mgr in ORG_NAMES else None
        orgs.append(dict(supervisory_org_id=f"SUP-{owner}", org_name=oname, org_code=code, parent_org_id=parent,
                         org_manager_worker_id=owner, division="MedSurg & Neurotechnology", region=region,
                         effective_date=REORG[owner][1] if owner in REORG else date(2026, 1, 1)))
    T["bronze_workday_supervisory_org"] = orgs

    chain = []
    for w in workers:
        wid = w["worker_id"]
        mgr = people[wid]["mgr"]
        hire = w["hire_date"]
        if wid in REORG:
            old, eff = REORG[wid]
            chain.append(dict(worker_id=wid, manager_worker_id=old, effective_from=hire, effective_to=eff - timedelta(days=1), change_reason="Hire"))
            chain.append(dict(worker_id=wid, manager_worker_id=mgr, effective_from=eff, effective_to=None, change_reason="Reorg"))
        elif wid in TRANSFER:
            old, eff = TRANSFER[wid]
            chain.append(dict(worker_id=wid, manager_worker_id=old, effective_from=hire, effective_to=eff - timedelta(days=1), change_reason="Hire"))
            chain.append(dict(worker_id=wid, manager_worker_id=mgr, effective_from=eff, effective_to=None, change_reason="Transfer"))
        elif wid in TERMINATED:
            chain.append(dict(worker_id=wid, manager_worker_id=mgr, effective_from=hire, effective_to=TERMINATED[wid], change_reason="Termination"))
        else:
            chain.append(dict(worker_id=wid, manager_worker_id=mgr, effective_from=hire, effective_to=None, change_reason="Hire"))
    T["bronze_workday_manager_chain"] = chain

    T["bronze_workday_cost_center"] = [
        dict(cost_center_id=c[0], cost_center_code=c[1], cost_center_name=c[2], company_code=c[3], company_name=c[4],
             country_code=c[5], currency=COUNTRY_CCY[c[5]], functional_area=c[6], cost_center_manager_worker_id=c[7])
        for c in COST_CENTERS
    ]

    # ---------------- Concur SAE / DDS / ADE / AppZen
    reports, entries, allocs, items, cards, atts, audits = [], [], [], [], [], [], []
    card_numbers = {}
    hcp_i = 0
    for ri, (emp, rname, purpose, start, submit_after, status, especs) in enumerate(R, start=1):
        p = people[emp]
        rid = f"RPT-{_hex('rpt', str(ri), n=10)}"
        reimb = COUNTRY_CCY[p["ctry"]]
        submit = start + timedelta(days=submit_after)
        appr, paystat = APPROVAL[status]
        end = start + timedelta(days=max((e["d"] for e in especs), default=0) + 1)
        total_posted = 0.0
        for ei, e in enumerate(especs, start=1):
            eid = f"ENT-{_hex('ent', str(ri), str(ei), n=10)}"
            tdate = start + timedelta(days=e["d"])
            ccy = e["ccy"]
            amt = _money(e["amt"], ccy)
            xr = round(FX[ccy] / FX[reimb], 6)
            posted = _money(amt * xr, reimb)
            personal = e.get("personal", 0.0)
            approved = _money(posted - personal * xr, reimb) if personal else posted
            total_posted += posted
            pay = e["pay"]
            card_id = None
            if pay == "IBCP":
                card_id = f"CTX-{_hex('ctx', eid, n=10)}"
                if emp not in card_numbers:
                    card_numbers[emp] = ("378282" if p["ctry"] in ("US", "CA", "GB", "JP") else "411111") + "".join(str(rng.randint(0, 9)) for _ in range(10 if p["ctry"] in ("US", "CA", "GB", "JP") else 10))
                cards.append(dict(
                    card_transaction_id=card_id, employee_id=emp, cardholder_name=f"{p['first']} {p['last']}".upper(),
                    card_number=card_numbers[emp], card_program="Amex Corporate" if card_numbers[emp].startswith("37") else "Citi Visa Corporate",
                    transaction_date=tdate, posted_date=tdate + timedelta(days=2), merchant_name=e["vendor"],
                    merchant_category_code=e.get("mcc", MCC_BY_TYPE[e["type"]]), merchant_city=e["city"], merchant_country=e["ctry"],
                    original_amount=amt, original_currency=ccy, billed_amount=posted, billed_currency=reimb,
                    transaction_status="Assigned to Report", matched_entry_id=eid))
            receipt = e.get("receipt", "Receipt Image Attached")
            attendees = e.get("attendees") or []
            nights = e.get("nights")
            entries.append(dict(
                entry_id=eid, report_id=rid, employee_id=emp, expense_type_code=e["type"],
                expense_type_name=POLICY_BY_CODE[e["type"]][1], transaction_date=tdate, vendor_name=e["vendor"],
                vendor_city=e["city"], vendor_country=e["ctry"], transaction_amount=amt, transaction_currency=ccy,
                exchange_rate=xr, posted_amount=posted, approved_amount=approved, payment_type_code=pay,
                payment_type_name=PAY_TYPE[pay], card_transaction_id=card_id, receipt_status=receipt,
                is_personal=False, has_attendees=bool(attendees), has_itemizations=bool(nights),
                business_purpose=f"{purpose} - {e['vendor']}", mileage_km=e.get("km")))
            # allocations (SAE journal): default CC, optional split
            gl = POLICY_BY_CODE[e["type"]][3]
            if e.get("split"):
                cc2, pct2 = e["split"]
                pct1 = 100 - pct2
                a1 = _money(posted * pct1 / 100, reimb)
                a2 = _money(posted - a1, reimb)
                allocs.append(dict(allocation_id=f"ALC-{_hex('alc', eid, '1', n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                   cost_center_id=p["cc"], allocation_pct=float(pct1), allocated_posted_amount=a1, gl_account=gl,
                                   project_code=None))
                allocs.append(dict(allocation_id=f"ALC-{_hex('alc', eid, '2', n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                   cost_center_id=cc2, allocation_pct=float(pct2), allocated_posted_amount=a2, gl_account=gl,
                                   project_code="IO-MEDED-26" if cc2 == "CC-US-4600" else None))
            else:
                allocs.append(dict(allocation_id=f"ALC-{_hex('alc', eid, '1', n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                   cost_center_id=p["cc"], allocation_pct=100.0, allocated_posted_amount=posted, gl_account=gl,
                                   project_code=None))
            # DDS itemizations for hotel folios: nights x room + tax (+ personal minibar), optionally short by `mismatch`
            if nights:
                mismatch = e.get("mismatch", 0.0)
                target = amt - mismatch
                room_total = (target - personal) / 1.12
                per_night = _money(room_total / nights, ccy)
                running = 0.0
                for n in range(nights):
                    items.append(dict(itemization_id=f"ITM-{_hex('itm', eid, str(n), n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                      itemization_type="Room Rate", itemization_date=tdate + timedelta(days=n), amount=per_night,
                                      currency=ccy, is_personal=False, is_billable=False))
                    running += per_night
                tax = _money(target - personal - running, ccy)
                items.append(dict(itemization_id=f"ITM-{_hex('itm', eid, 'tax', n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                  itemization_type="Room Tax", itemization_date=tdate + timedelta(days=nights - 1), amount=tax,
                                  currency=ccy, is_personal=False, is_billable=False))
                if personal:
                    items.append(dict(itemization_id=f"ITM-{_hex('itm', eid, 'minibar', n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                      itemization_type="Minibar (Personal)", itemization_date=tdate, amount=_money(personal, ccy),
                                      currency=ccy, is_personal=True, is_billable=False))
            # ADE attendees: one row per attendee (attendee_count = 1); shares sum to the entry amount
            if attendees:
                heads = []
                for (atype, n) in attendees:
                    for k in range(n):
                        heads.append(atype)
                share = _money(amt / len(heads), ccy)
                for k, atype in enumerate(heads):
                    amount_k = _money(amt - share * (len(heads) - 1), ccy) if k == 0 else share
                    if atype == "EMPLOYEE":
                        if k == 0:
                            first, last, title, inst, ctry_a = p["first"], p["last"], p["title"], "Stryker", p["ctry"]
                            att_id = f"EMP-{emp}"
                        else:
                            other = [w for w in PEOPLE if w[0] != emp and (w[6] == emp or w[6] == p["mgr"] or w[0] == p["mgr"])]
                            pick = other[(ri + k) % len(other)] if other else PEOPLE[(ri + k) % len(PEOPLE)]
                            first, last = (dep_first, dep_last) if pick[0] == DEPLOYER_WORKER_ID else (pick[1], pick[2])
                            title, inst, ctry_a, att_id = pick[3], "Stryker", pick[5], f"EMP-{pick[0]}"
                        npi = None
                        spec = None
                    elif atype == "HCP":
                        first = FIRST_NAMES_HCP[hcp_i % len(FIRST_NAMES_HCP)]
                        last = LAST_NAMES_HCP[(hcp_i * 7) % len(LAST_NAMES_HCP)]
                        hcp_i += 1
                        title = "MD" if e["ctry"] in ("US", "CA") else "Dr. med." if e["ctry"] == "DE" else "Dr"
                        inst = rng.choice(HOSPITALS.get(e["ctry"], HOSPITALS["US"]))
                        ctry_a = e["ctry"]
                        npi = f"1{rng.randint(100000000, 999999999)}" if e["ctry"] == "US" else f"LIC-{e['ctry']}-{rng.randint(100000, 999999)}"
                        spec = rng.choice(SPECIALTIES)
                        att_id = f"HCP-{_hex('hcp', first, last, n=8)}"
                    elif atype == "GOVOFF":
                        first, last = "Bernard", "Lefevre"
                        title, inst, ctry_a, npi, spec = "Directeur des achats", "Hospices Civils de Lyon (public)", "FR", None, None
                        att_id = "GOV-FR-0001"
                    else:
                        first = FIRST_NAMES_HCP[(hcp_i + 11) % len(FIRST_NAMES_HCP)]
                        last = LAST_NAMES_HCP[(hcp_i * 5 + 3) % len(LAST_NAMES_HCP)]
                        hcp_i += 1
                        title, inst, ctry_a, npi, spec = "Procurement Lead", rng.choice(GUEST_COMPANIES), e["ctry"], None, None
                        att_id = f"BG-{_hex('bg', first, last, n=8)}"
                    atts.append(dict(attendee_row_id=f"ATT-{_hex('att', eid, str(k), n=10)}", entry_id=eid, report_id=rid, employee_id=emp,
                                     attendee_id=att_id, attendee_type=atype, attendee_first_name=first, attendee_last_name=last,
                                     attendee_title=title, company_or_institution=inst, hcp_npi=npi, hcp_specialty=spec,
                                     attendee_country=ctry_a, attendee_amount=amount_k, currency=ccy, attendee_count=1))
            # AppZen audit result
            az = e.get("az")
            if az:
                score, flags, action, recovery, details = az
            else:
                score = rng.randint(4, 29)
                flags, action, recovery, details = [], "APPROVE", 0.0, "No risk indicators; receipt and policy checks passed"
            level = "HIGH" if score >= 80 else "MEDIUM" if score >= 40 else "LOW"
            audits.append(dict(audit_id=f"AZ-{_hex('az', eid, n=12)}", entry_id=eid, report_id=rid, employee_id=emp,
                               audited_at=datetime.combine(submit + timedelta(days=1), datetime.min.time()) + timedelta(hours=3 + (ei % 5)),
                               risk_score=score, risk_level=level, flags="|".join(flags), flag_details=details,
                               recommended_action=action, potential_recovery_usd=round(recovery, 2), model_version="appzen-audit-2026.11"))
        reports.append(dict(
            report_id=rid, report_key=40_000_000 + ri * 137, employee_id=emp, employee_first_name=p["first"], employee_last_name=p["last"],
            report_name=rname, report_purpose=purpose, report_submit_date=submit, report_start_date=start, report_end_date=end,
            approval_status_code=status, approval_status=appr, payment_status=paystat,
            pending_since=submit if status in ("A_PEND", "A_RESU") else submit + timedelta(days=3),
            reimbursement_currency=reimb, report_total_posted=_money(total_posted, reimb), approver_employee_id=p["mgr"] or emp,
            policy_name=f"Stryker {p['ctry']} T&E Policy 2026", sae_batch_id=f"SAE-{EXTRACT_DATE:%Y%m%d}-{(ri % 3) + 1:02d}",
            sae_extract_date=EXTRACT_DATE))

    for i, (emp, d_, merchant, mcc, city, ctry, amt, ccy, status) in enumerate(UNEXPENSED_CARD, start=1):
        p = people[emp]
        reimb = COUNTRY_CCY[p["ctry"]]
        if emp not in card_numbers:
            card_numbers[emp] = ("378282" if p["ctry"] in ("US", "CA", "GB", "JP") else "411111") + "".join(str(rng.randint(0, 9)) for _ in range(10))
        cards.append(dict(
            card_transaction_id=f"CTX-{_hex('ctx-unexp', str(i), n=10)}", employee_id=emp, cardholder_name=f"{p['first']} {p['last']}".upper(),
            card_number=card_numbers[emp], card_program="Amex Corporate" if card_numbers[emp].startswith("37") else "Citi Visa Corporate",
            transaction_date=d_, posted_date=d_ + timedelta(days=2), merchant_name=merchant, merchant_category_code=mcc,
            merchant_city=city, merchant_country=ctry, original_amount=_money(amt, ccy), original_currency=ccy,
            billed_amount=_money(amt * FX[ccy] / FX[reimb], reimb), billed_currency=reimb, transaction_status=status,
            matched_entry_id=None))

    T["bronze_concur_sae_report"] = reports
    T["bronze_concur_sae_entry"] = entries
    T["bronze_concur_sae_allocation"] = allocs
    T["bronze_concur_dds_itemization"] = items
    T["bronze_concur_dds_card_transaction"] = cards
    T["bronze_concur_ade_attendee"] = atts
    T["bronze_appzen_audit_result"] = audits
    T["ref_fx_rate"] = [dict(currency=c, rate_to_usd=r, rate_date=date(2026, 11, 30), source="Month-end reference rate (synthetic)")
                        for c, r in FX.items()]
    T["ref_expense_policy"] = [dict(expense_type_code=p[0], expense_type_name=p[1], expense_category=p[2], gl_account=p[3],
                                    receipt_required_over_usd=p[4], per_attendee_cap_usd=p[5], hcp_reportable=p[6]) for p in POLICY]
    return Bundle(tables=T, deployer_email=deployer_email)


def persona_principal(worker_id: str, deployer_email: str) -> str:
    """The Databricks principal (work email) that maps to a worker in this synthetic tree."""
    if worker_id == DEPLOYER_WORKER_ID:
        return deployer_email.strip().lower()
    for (wid, first, last, *_rest) in PEOPLE:
        if wid == worker_id:
            return f"{first.lower()}.{last.lower().replace(' ', '')}@{DEMO_DOMAIN}"
    raise KeyError(worker_id)
