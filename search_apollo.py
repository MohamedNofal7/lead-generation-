import os
import httpx
from dotenv import load_dotenv

load_dotenv()

APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
if not APOLLO_API_KEY:
    raise SystemExit("APOLLO_API_KEY not found in .env")

HEADERS = {"X-Api-Key": APOLLO_API_KEY, "Content-Type": "application/json"}

TITLES = [
    "CFO",
    "Chief Financial Officer",
    "Finance Director",
    "IT Director",
    "Head of IT",
    "CTO",
    "CEO",
    "Managing Director",
    "General Manager",
    "COO",
    "Digital Transformation Manager",
    "Operations Director",
    "Financial Controller",
    "IT Manager",
    "Technology Manager",
]

resp = httpx.post(
    "https://api.apollo.io/api/v1/contacts/search",
    json={
        "q_organization_name": "Unifrutti Group",
        "contact_titles": TITLES,
        "per_page": 10,
    },
    headers=HEADERS,
    timeout=15,
)

print(f"Status: {resp.status_code}\n")

if resp.status_code != 200:
    print(resp.text[:500])
else:
    contacts = resp.json().get("contacts", [])
    print(f"Contacts found: {len(contacts)}\n")
    for i, c in enumerate(contacts, start=1):
        name = c.get("name") or f"{c.get('first_name', '')} {c.get('last_name', '')}".strip()
        print(f"{i}. {name}")
        print(f"   Title    : {c.get('title') or 'N/A'}")
        print(f"   Email    : {c.get('email') or 'N/A'}")
        print(f"   LinkedIn : {c.get('linkedin_url') or 'N/A'}")
        print()
