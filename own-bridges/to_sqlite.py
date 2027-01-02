"""Copies the database of a bridge on the server (Postgres) into one for a device (SQLite), for move-to-device.sh.

  python3 to_sqlite.py <postgres URI> <bridge.db> [--without-sign-in]

bridge.db has the tables already, made by the same version of the bridge. Nothing is changed in Postgres.
--without-sign-in leaves out the accounts and their keys, for trying it: a messenger doesn't let two use one sign-in.
"""
import re
import sqlite3
import sys

import psycopg2
import psycopg2.extras

SIGN_IN = re.compile(
    "user_login|user_portal|backfill_task|whatsmeow_(?!version|lid_map).*|signalmeow_(?!version).*"
    "|whatsapp_(history_sync|media_backfill).*|telegram_(user|channel)_state"
    "|meta_(.*_device|.*_web_push|.*_nonce|instagram_seq_id|reconnection_state)"
)
BATCH = 5000


def convert(value):
    if isinstance(value, memoryview):
        return bytes(value)
    if isinstance(value, bool):
        return int(value)
    if value is None or isinstance(value, (int, float, str, bytes)):
        return value
    raise TypeError(f"Unexpected {type(value).__name__}")


def main(uri: str, path: str, without_sign_in: bool) -> None:
    source = psycopg2.connect(uri)
    source.set_session(readonly=True, isolation_level="REPEATABLE READ")
    # As the text it is, not parsed and written anew.
    psycopg2.extras.register_default_jsonb(source, loads=lambda text: text)
    target = sqlite3.connect(path, isolation_level=None)
    target.execute("PRAGMA foreign_keys = OFF")
    with source.cursor() as cursor:
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        tables = {name for name, in cursor}
    there = {name for name, in target.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    with source.cursor() as cursor:
        cursor.execute("SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = 'compat'")
        version_tables = sorted(name for name, in cursor)
    for versions in version_tables:
        if versions not in there:
            # Of a part the bridge had once: whether anything is in it is seen below.
            print(f"The device's bridge has no {versions}")
            tables.remove(versions)
            continue
        with source.cursor() as cursor:
            cursor.execute(f'SELECT version FROM "{versions}"')
            ours, theirs = cursor.fetchone()[0], target.execute(f'SELECT version FROM "{versions}"').fetchone()[0]
            if ours != theirs:
                raise SystemExit(f"{versions} is {ours} on the server and {theirs} on the device: update the older one first")
    missing = []
    target.execute("BEGIN")
    for table in sorted(tables):
        if without_sign_in and SIGN_IN.fullmatch(table):
            continue
        with source.cursor() as cursor:
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s", (table,))
            columns = [name for name, in cursor]
            cursor.execute(f'SELECT count(*) FROM "{table}"')
            count = cursor.fetchone()[0]
        if table not in there:
            if count:
                missing.append(f"{table} ({count} rows)")
            continue
        known = {row[1] for row in target.execute(f'PRAGMA table_info("{table}")')}
        if unknown := [name for name in columns if name not in known]:
            raise SystemExit(f"The device's {table} has no {', '.join(unknown)}")
        names = ", ".join(f'"{name}"' for name in columns)
        target.execute(f'DELETE FROM "{table}"')
        insert = f'INSERT INTO "{table}" ({names}) VALUES ({", ".join("?" * len(columns))})'
        with source.cursor("rows") as cursor:
            cursor.itersize = BATCH
            cursor.execute(f'SELECT {names} FROM "{table}"')
            while rows := cursor.fetchmany(BATCH):
                target.executemany(insert, [[convert(value) for value in row] for row in rows])
        copied = target.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        if copied != count:
            raise SystemExit(f"{table}: {copied} of {count} rows were copied")
        if count:
            print(f"{table}: {count}")
    if missing:
        raise SystemExit(f"The device's bridge doesn't have {', '.join(missing)}")
    if not without_sign_in and (broken := target.execute("PRAGMA foreign_key_check").fetchall()):
        raise SystemExit(f"Rows that refer to none: {sorted({row[0] for row in broken})}")
    # The keys its bot signs its device with are made on the device, also when that's done a second time.
    target.execute("INSERT OR REPLACE INTO kv_store (bridge_id, key, value) SELECT DISTINCT bridge_id, 'recovery_key', 'overwrite' FROM portal")
    target.execute("COMMIT")
    target.execute("VACUUM")
    target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    target.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--without-sign-in" in sys.argv[3:])
