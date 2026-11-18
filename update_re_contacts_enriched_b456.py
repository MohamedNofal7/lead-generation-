"""
update_re_contacts_enriched_b456.py
Writes Apollo enrichment for RE contacts batches 4-6 (25 records) into data/leadgen.db.

- Matches existing contacts on apollo_id (no inserts; UPDATE only).
- Sets: last_name, full_name, email, email_verified, linkedin_url.
- raw_data: read-modify-write -> flips pending_enrichment to false, preserves all other keys.
- Idempotent: re-running produces the same end state.
- email_verified is set to 0 for two records flagged as low-confidence (see FLAGGED below);
  all others verified (non-catchall) -> 1.

Run from project root:  python update_re_contacts_enriched_b456.py
"""
import json
import sqlite3
import os
import sys

DB_PATH = os.path.join("data", "leadgen.db")

# email_verified is forced to 0 for these apollo_ids (suspect Apollo matches):
#  - 68396d966882de00012de5c2  Muhammad Khan @ Emaar: name/title/email/linkedin all inconsistent,
#    email m.umar@emaar.ae is catchall and local-part matches neither name.
#  - 57e0267da6da980af0f02049  Ali Shaaban @ Emaar Alamiraat: verified but catchall domain, Jordan org.
FLAGGED_UNVERIFIED = {
    "68396d966882de00012de5c2",
    "57e0267da6da980af0f02049",
}

# Embedded as a JSON string and parsed with json.loads (avoids Python-literal null/None bug).
DATA_JSON = r"""
[
  {"apollo_id":"669a29712f96600001e13cf1","last_name":"Milhem","full_name":"Ayham Milhem","email":"amilhem@darglobal.co.uk","linkedin_url":"http://www.linkedin.com/in/ayham-milhem-b6052426a"},
  {"apollo_id":"6879d57434c508000129c6ba","last_name":"Shinde","full_name":"Kiran Shinde","email":"kiran.shinde@alhamra.ae","linkedin_url":"http://www.linkedin.com/in/kiran-shinde-41554611b"},
  {"apollo_id":"66fa5005e935bd0001c3197e","last_name":"Benmoussa","full_name":"Farid Benmoussa","email":"farid.benmoussa@omniyat.com","linkedin_url":"http://www.linkedin.com/in/farid-benmoussa"},
  {"apollo_id":"60f18d71165490000134a4f9","last_name":"Alami","full_name":"Reda Alami","email":"reda.alami@thefirstgroup.com","linkedin_url":"http://www.linkedin.com/in/reda-mechiche-alami-mba-32273813"},
  {"apollo_id":"5e5cb2b34f00810001fff67c","last_name":"Goradia","full_name":"Jitesh Goradia","email":"jgoradia@darglobal.co.uk","linkedin_url":"http://www.linkedin.com/in/jitesh-goradia"},
  {"apollo_id":"61154f49c99893000106b375","last_name":"Shukla","full_name":"Sourabh Shukla","email":"sourabh.shukla@samana-group.com","linkedin_url":"http://www.linkedin.com/in/sourabhshukla"},
  {"apollo_id":"685cefb92555780001a7a622","last_name":"Binghatti","full_name":"Katralnada Binghatti","email":"ka@binghatti.com","linkedin_url":"http://www.linkedin.com/in/katralnada-binghatti-5598bb250"},
  {"apollo_id":"5ab9577ca6da9815b296ddad","last_name":"Issa","full_name":"Ahmed Issa","email":"aissa@emaar.com","linkedin_url":"http://www.linkedin.com/in/ahmed-issa-9596554a"},
  {"apollo_id":"60eef2cfef52470001cb89cf","last_name":"Singh","full_name":"Vikram Singh","email":"vikram.singh@samana-group.com","linkedin_url":"http://www.linkedin.com/in/vikramvirsingh"},
  {"apollo_id":"600b995ea875e300012df5cc","last_name":"Roopchand","full_name":"Simon Roopchand","email":"sroopchand@aldarestates.com","linkedin_url":"http://www.linkedin.com/in/simon-roopchand-a3600a24"},
  {"apollo_id":"66f3b286aa15c80001b47e23","last_name":"Burns","full_name":"Rob Burns","email":"rob.burns@thefirstgroup.com","linkedin_url":"http://www.linkedin.com/in/rob-burns-7a731626"},
  {"apollo_id":"54c20ffc7468697af771df74","last_name":"Imtiaz","full_name":"Masih Imtiaz","email":"m.imtiaz@imtiaz.ae","linkedin_url":"http://www.linkedin.com/in/masih-imtiaz-309541a9"},
  {"apollo_id":"5e6b4133428dbd0001ada9f7","last_name":"Hammam","full_name":"Eslam Hammam","email":"hammam.eslam@reportageuae.com","linkedin_url":"http://www.linkedin.com/in/eslam-hammam-550a68171"},
  {"apollo_id":"65b90c9acefc6100013de8ca","last_name":"Hamdan","full_name":"Sulieman Hamdan","email":"sulieman.hamdan@miral.ae","linkedin_url":"http://www.linkedin.com/in/sulieman-hamdan-mba-crp-45856216"},
  {"apollo_id":"6684f715eb903f00010e303a","last_name":"Noto","full_name":"Giuseppe Noto","email":"giuseppe.noto@altadevelopment.ae","linkedin_url":"http://www.linkedin.com/in/giuseppe-noto"},
  {"apollo_id":"5c468e1da3ae619ffe06f9b0","last_name":"Kumar","full_name":"Vineet Kumar","email":"vineetk@deyaar.ae","linkedin_url":"http://www.linkedin.com/in/vineet-kumar-4645b43b"},
  {"apollo_id":"678105848c78fa0001cd9146","last_name":"Das","full_name":"Vipin Das","email":"vipin.das@sobharealty.com","linkedin_url":"http://www.linkedin.com/in/vipin-das-188b4225"},
  {"apollo_id":"66f0eed4517b2000018b7395","last_name":"Al-Dhaheri","full_name":"Suwaidan Al-Dhaheri","email":"suwaidan.aldhaheri@imkan.ae","linkedin_url":"http://www.linkedin.com/in/suwaidan-al-dhaheri-a91851254"},
  {"apollo_id":"6638b95970b596000199a203","last_name":"Qatami","full_name":"Saeed Qatami","email":"salqatami@deyaar.ae","linkedin_url":"http://www.linkedin.com/in/saeed-mohammed-al-qatami-709a53b9"},
  {"apollo_id":"6107d4529fcb4b000125470b","last_name":"Wakim","full_name":"Carlos-Antonio Wakim","email":"cwakim@bloomholding.com","linkedin_url":"http://www.linkedin.com/in/carlos-antonio-wakim-96335b11"},
  {"apollo_id":"6500464fa4c8640001299a29","last_name":"Geddam","full_name":"Rama Geddam","email":"rgeddam@darglobal.co.uk","linkedin_url":"http://www.linkedin.com/in/rgeddam"},
  {"apollo_id":"68396d966882de00012de5c2","last_name":"Khan","full_name":"Muhammad Khan","email":"m.umar@emaar.ae","linkedin_url":"http://www.linkedin.com/in/muhammad-muneeb-khan-5482251b1"},
  {"apollo_id":"57e0267da6da980af0f02049","last_name":"Shaaban","full_name":"Ali Shaaban","email":"s.ali@emaar.ae","linkedin_url":"http://www.linkedin.com/in/ali-raouf-shaaban-05568288"},
  {"apollo_id":"6434837d05c58a000109dcef","last_name":"Abdallah","full_name":"Norhan Abdallah","email":"nabdallah@emaar.ae","linkedin_url":"http://www.linkedin.com/in/norhan-abdallah-40ab56205"},
  {"apollo_id":"60f65873713c010001f67a42","last_name":"Goilkar","full_name":"Tabrez Goilkar","email":"tabrez.goilkar@elitegroupholding.com","linkedin_url":"http://www.linkedin.com/in/tabrezgoilkar"}
]
"""


def main():
    if not os.path.exists(DB_PATH):
        print(f"ERROR: {DB_PATH} not found. Run from project root.")
        sys.exit(1)

    rows = json.loads(DATA_JSON)
    print(f"Loaded {len(rows)} enrichment records from embedded JSON.")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    updated = 0
    not_found = 0
    flagged = []
    missing_ids = []

    for r in rows:
        apollo_id = r["apollo_id"]
        cur.execute(
            "SELECT id, raw_data FROM contacts WHERE apollo_id = ?", (apollo_id,)
        )
        existing = cur.fetchone()
        if existing is None:
            not_found += 1
            missing_ids.append(apollo_id)
            continue

        # read-modify-write raw_data, preserving existing keys
        try:
            raw = json.loads(existing["raw_data"]) if existing["raw_data"] else {}
            if not isinstance(raw, dict):
                raw = {"_legacy": raw}
        except (json.JSONDecodeError, TypeError):
            raw = {}
        raw["pending_enrichment"] = False

        email_verified = 0 if apollo_id in FLAGGED_UNVERIFIED else 1
        if email_verified == 0:
            flagged.append(r["full_name"])

        cur.execute(
            """
            UPDATE contacts
               SET last_name = ?,
                   full_name = ?,
                   email = ?,
                   email_verified = ?,
                   linkedin_url = ?,
                   raw_data = ?,
                   updated_at = CURRENT_TIMESTAMP
             WHERE apollo_id = ?
            """,
            (
                r["last_name"],
                r["full_name"],
                r["email"],
                email_verified,
                r["linkedin_url"],
                json.dumps(raw),
                apollo_id,
            ),
        )
        updated += cur.rowcount

    conn.commit()

    # verification pass: how many of these apollo_ids now have pending_enrichment false + an email
    placeholders = ",".join("?" for _ in rows)
    ids = [r["apollo_id"] for r in rows]
    cur.execute(
        f"SELECT COUNT(*) FROM contacts WHERE apollo_id IN ({placeholders}) AND email IS NOT NULL AND email != ''",
        ids,
    )
    with_email = cur.fetchone()[0]

    conn.close()

    print("-" * 50)
    print(f"Updated (matched on apollo_id): {updated}")
    print(f"Not found in DB:                {not_found}")
    print(f"Total records processed:        {len(rows)}")
    print(f"Verify: rows now holding email: {with_email}/{len(rows)}")
    if flagged:
        print(f"email_verified=0 (flagged low-confidence): {', '.join(flagged)}")
    if missing_ids:
        print("MISSING apollo_ids (no contact row):")
        for m in missing_ids:
            print(f"  {m}")


if __name__ == "__main__":
    main()
