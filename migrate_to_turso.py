"""
migrate_to_turso.py  (v2)

One-time migration: copies every table from your local SQLite DB into a
Turso (libSQL) cloud database. Schema-agnostic (reads sqlite_master, so it
works regardless of your actual table/column names) and idempotent (safe
to re-run — skips rows whose primary key already exists on Turso).

v2 changes:
  - Tables are inserted in foreign-key dependency order (parents before
    children), so FK constraints don't fail on ordering alone.
  - Rows that still fail an FK check are collected and retried after all
    other tables load; anything still failing after that is a genuine
    orphan in the source data and gets reported, not silently dropped.
  - Per-row failures no longer abort the whole migration.

SETUP:
  1. Create a database at https://turso.tech.
  2. Copy the Database URL and generate an auth token from the dashboard.
  3. Set env vars (PowerShell) — paste the REAL values, no angle brackets:
       $env:TURSO_DATABASE_URL="libsql://your-db.turso.io"
       $env:TURSO_AUTH_TOKEN="eyJ...full token..."
  4. pip install libsql

USAGE:
  python migrate_to_turso.py data/leadgen.db
"""

import sys
import os
import sqlite3
import libsql


def sort_tables_by_dependency(src, table_names):
    """Return table names ordered so a table's FK parents come first."""
    deps = {}
    for name in table_names:
        fks = src.execute(f"PRAGMA foreign_key_list({name})").fetchall()
        parents = {fk["table"] for fk in fks if fk["table"] in table_names and fk["table"] != name}
        deps[name] = parents

    ordered = []
    remaining = dict(deps)

    while remaining:
        ready = [t for t, parents in remaining.items() if not (parents - set(ordered))]
        if not ready:
            # Circular FK dependency — fall back to original order for the rest.
            print(f"WARNING: circular FK dependency among {list(remaining)} — using source order.")
            ordered.extend(remaining.keys())
            break
        for t in sorted(ready):
            ordered.append(t)
            del remaining[t]

    return ordered


def main():
    if len(sys.argv) < 2:
        print("Usage: python migrate_to_turso.py <path-to-sqlite-db>")
        sys.exit(1)

    local_path = sys.argv[1]
    turso_url = os.environ.get("TURSO_DATABASE_URL")
    turso_token = os.environ.get("TURSO_AUTH_TOKEN")

    if not turso_url or not turso_token:
        print("ERROR: set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN env vars first.")
        sys.exit(1)

    if not os.path.exists(local_path):
        print(f"ERROR: local db not found at {local_path}")
        sys.exit(1)

    src = sqlite3.connect(local_path)
    src.row_factory = sqlite3.Row

    dst = libsql.connect(database=turso_url, auth_token=turso_token)

    tables = src.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()

    if not tables:
        print("No tables found in source DB. Nothing to migrate.")
        return

    create_sql_by_name = {t["name"]: t["sql"] for t in tables}
    table_names = set(create_sql_by_name)
    ordered_names = sort_tables_by_dependency(src, table_names)

    print(f"Migration order: {' -> '.join(ordered_names)}\n")

    summary = {}
    deferred = []  # (table, col_list, placeholders, values, error)

    for name in ordered_names:
        create_sql = create_sql_by_name[name]

        dst.execute(create_sql.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
        dst.commit()

        cols_info = src.execute(f"PRAGMA table_info({name})").fetchall()
        col_names = [c["name"] for c in cols_info]
        pk_cols = [c["name"] for c in cols_info if c["pk"] > 0]

        if not pk_cols:
            print(f"WARNING: {name} has no primary key — dedup skipped, may duplicate on re-run.")

        existing_pks = set()
        if pk_cols:
            pk_col_list = ",".join(pk_cols)
            for r in dst.execute(f"SELECT {pk_col_list} FROM {name}").fetchall():
                existing_pks.add(r[0] if len(pk_cols) == 1 else tuple(r))

        rows = src.execute(f"SELECT * FROM {name}").fetchall()
        col_list = ",".join(col_names)
        placeholders = ",".join(["?"] * len(col_names))
        sql = f"INSERT INTO {name} ({col_list}) VALUES ({placeholders})"

        inserted = skipped = failed = 0

        for row in rows:
            values = tuple(row[c] for c in col_names)

            if pk_cols:
                pk_val = row[pk_cols[0]] if len(pk_cols) == 1 else tuple(row[pk] for pk in pk_cols)
                if pk_val in existing_pks:
                    skipped += 1
                    continue

            try:
                dst.execute(sql, values)
                if pk_cols:
                    existing_pks.add(pk_val)
                inserted += 1
            except Exception as e:
                deferred.append((name, sql, values, str(e)))
                failed += 1

        dst.commit()
        summary[name] = {
            "inserted": inserted,
            "skipped": skipped,
            "deferred": failed,
            "source_total": len(rows),
        }
        print(f"{name}: inserted={inserted} skipped={skipped} deferred={failed} source_total={len(rows)}")

    # Retry pass: rows that failed may now have their parents present.
    if deferred:
        print(f"\nRetrying {len(deferred)} deferred row(s)...")
        still_failing = []
        for name, sql, values, _ in deferred:
            try:
                dst.execute(sql, values)
                summary[name]["inserted"] += 1
                summary[name]["deferred"] -= 1
            except Exception as e:
                still_failing.append((name, values, str(e)))
        dst.commit()

        if still_failing:
            print(f"\n!! {len(still_failing)} row(s) could not be migrated (likely orphaned FK references):")
            for name, values, err in still_failing[:20]:
                print(f"  [{name}] {values}")
                print(f"      -> {err}")
            if len(still_failing) > 20:
                print(f"  ... and {len(still_failing) - 20} more")
        else:
            print("All deferred rows inserted successfully on retry.")

    print("\n--- Migration summary ---")
    for t, stats in summary.items():
        flag = "" if stats["inserted"] + stats["skipped"] == stats["source_total"] else "   <-- MISMATCH"
        print(f"  {t}: {stats}{flag}")

    src.close()


if __name__ == "__main__":
    main()
