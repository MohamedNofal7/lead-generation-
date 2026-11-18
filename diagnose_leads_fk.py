"""
diagnose_leads_fk.py

Read-only diagnostic. Finds orphaned foreign-key references in the local
SQLite DB — rows whose parent record no longer exists. These are the rows
Turso rejects, because SQLite does not enforce foreign keys by default
(PRAGMA foreign_keys is OFF unless explicitly turned on) while libSQL/Turso does.

Makes NO changes. Safe to run anytime.

USAGE:
  python diagnose_leads_fk.py data/leadgen.db
"""

import sys
import os
import sqlite3


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "data/leadgen.db"

    if not os.path.exists(path):
        print(f"ERROR: db not found at {path}")
        sys.exit(1)

    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    print(f"Local FK enforcement setting: {con.execute('PRAGMA foreign_keys').fetchone()[0]} (0=off, 1=on)\n")

    # Show the leads schema so we can see which FK columns exist
    schema = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='leads'"
    ).fetchone()
    if schema:
        print("--- leads schema ---")
        print(schema["sql"])
        print()

    # Built-in integrity check across the whole DB
    print("--- PRAGMA foreign_key_check (whole DB) ---")
    violations = con.execute("PRAGMA foreign_key_check").fetchall()
    if not violations:
        print("None reported.\n")
    else:
        by_table = {}
        for v in violations:
            key = (v[0], v[3])  # (child table, fk index)
            by_table.setdefault(key, []).append(v[1])  # rowid
        for (tbl, fkid), rowids in by_table.items():
            print(f"{tbl}: {len(rowids)} orphaned row(s), fk#{fkid}")
            print(f"   sample rowids: {rowids[:10]}")
        print()

    # Explicit per-FK breakdown for leads
    fks = con.execute("PRAGMA foreign_key_list(leads)").fetchall()
    if fks:
        print("--- leads foreign keys, orphan counts ---")
        for fk in fks:
            child_col = fk["from"]
            parent_tbl = fk["table"]
            parent_col = fk["to"] or "rowid"
            q = f"""
                SELECT COUNT(*) FROM leads l
                WHERE l.{child_col} IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM {parent_tbl} p WHERE p.{parent_col} = l.{child_col}
                  )
            """
            count = con.execute(q).fetchone()[0]
            print(f"  leads.{child_col} -> {parent_tbl}.{parent_col}: {count} orphan(s)")

            if count:
                sample = con.execute(f"""
                    SELECT l.rowid, l.{child_col} FROM leads l
                    WHERE l.{child_col} IS NOT NULL
                      AND NOT EXISTS (
                          SELECT 1 FROM {parent_tbl} p WHERE p.{parent_col} = l.{child_col}
                      )
                    LIMIT 10
                """).fetchall()
                print(f"     sample (rowid, {child_col}): {[tuple(r) for r in sample]}")
        print()

    con.close()
    print("Done. No changes were made.")


if __name__ == "__main__":
    main()
