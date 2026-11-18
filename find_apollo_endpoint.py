import os
import httpx
from dotenv import load_dotenv

load_dotenv()

APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
if not APOLLO_API_KEY:
    raise SystemExit("APOLLO_API_KEY not found in .env")

print(f"Key: {APOLLO_API_KEY[:10]}... (length {len(APOLLO_API_KEY)})\n")

BASE = "https://api.apollo.io/v1"
HEADERS = {"X-Api-Key": APOLLO_API_KEY, "Content-Type": "application/json"}

endpoints = [
    (
        "POST",
        "/mixed_people/search",
        {"q_keywords": "Agthia Group", "per_page": 1},
    ),
    (
        "POST",
        "/people/search",
        {"q_keywords": "Agthia Group", "per_page": 1},
    ),
    (
        "POST",
        "/contacts/search",
        {"q_keywords": "Agthia Group", "per_page": 1},
    ),
    (
        "POST",
        "/mixed_companies/search",
        {"q_organization_name": "Agthia Group", "per_page": 1},
    ),
    (
        "POST",
        "/organizations/search",
        {"q_organization_name": "Agthia Group", "per_page": 1},
    ),
    (
        "POST",
        "/organizations/enrich",
        {"name": "Agthia Group"},
    ),
    (
        "GET",
        "/auth/health",
        {},
    ),
]

print(f"{'Endpoint':<40} {'Status':<8} Result")
print("-" * 75)

for method, path, payload in endpoints:
    try:
        if method == "GET":
            resp = httpx.get(BASE + path, headers=HEADERS, timeout=15)
        else:
            resp = httpx.post(BASE + path, json=payload, headers=HEADERS, timeout=15)

        status = resp.status_code
        if status == 200:
            data = resp.json()
            # Show a quick summary of what came back
            keys = list(data.keys())[:4]
            result = f"OK — keys: {keys}"
        elif status == 403:
            result = "FORBIDDEN (plan restriction)"
        elif status == 401:
            result = "UNAUTHORIZED (bad key)"
        elif status == 404:
            result = "NOT FOUND"
        elif status == 422:
            result = "UNPROCESSABLE (bad payload)"
        else:
            result = resp.text[:80]

        print(f"{method} {path:<37} {status:<8} {result}")

    except Exception as e:
        print(f"{method} {path:<37} ERROR    {e}")

print()
print("Look for any line with status 200 — those are the endpoints your key can use.")
