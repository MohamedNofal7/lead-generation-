import os
import httpx
from dotenv import load_dotenv

load_dotenv()

APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
if not APOLLO_API_KEY:
    raise SystemExit("APOLLO_API_KEY not found in .env")

print(f"API key loaded: {APOLLO_API_KEY[:10]}... (length {len(APOLLO_API_KEY)})\n")

HEADERS = {"X-Api-Key": APOLLO_API_KEY, "Content-Type": "application/json"}
BASE = "https://api.apollo.io/api/v1"

# ── 1. Company search ────────────────────────────────────────────────────────
print("=" * 50)
print("1. POST /mixed_companies/search — Agthia Group")
print("=" * 50)

resp = httpx.post(
    f"{BASE}/mixed_companies/search",
    json={"q_organization_name": "Agthia Group", "per_page": 1},
    headers=HEADERS,
    timeout=15,
)
print(f"Status: {resp.status_code}")
if resp.status_code == 200:
    orgs = resp.json().get("organizations", [])
    if orgs:
        o = orgs[0]
        print(f"  Name     : {o.get('name')}")
        print(f"  Domain   : {o.get('primary_domain')}")
        print(f"  Industry : {o.get('industry')}")
        print(f"  Employees: {o.get('estimated_num_employees')}")
        print(f"  Country  : {o.get('country')}")
    else:
        print("  No companies returned.")
else:
    print(f"  Error: {resp.text[:300]}")

# ── 2. Contacts search ───────────────────────────────────────────────────────
print()
print("=" * 50)
print("2. POST /contacts/search — Agthia Group contacts")
print("=" * 50)

resp = httpx.post(
    f"{BASE}/contacts/search",
    json={
        "q_organization_name": "Agthia Group",
        "contact_titles": [
            "CFO", "Finance Director", "IT Director", "CEO",
            "Managing Director", "COO", "Operations Manager",
        ],
        "per_page": 3,
    },
    headers=HEADERS,
    timeout=15,
)
print(f"Status: {resp.status_code}")
if resp.status_code == 200:
    contacts = resp.json().get("contacts", [])
    print(f"Contacts returned: {len(contacts)}\n")
    for i, c in enumerate(contacts, start=1):
        name = c.get("name") or f"{c.get('first_name', '')} {c.get('last_name', '')}".strip()
        print(f"  {i}. {name}")
        print(f"     Title    : {c.get('title') or 'N/A'}")
        print(f"     Email    : {c.get('email') or 'N/A'}")
        print(f"     LinkedIn : {c.get('linkedin_url') or 'N/A'}")
        print()
    credits_used = sum(1 for c in contacts if c.get("email"))
    print(f"Credits used: {credits_used} (1 per contact with revealed email)")
else:
    print(f"  Error: {resp.text[:300]}")
