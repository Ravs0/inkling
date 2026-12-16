"""Manage Inkling licence keys.

    python admin.py add "Priya Nair (order 1043)" [--daily 300]   → prints a new key (shown once; only its hash is stored)
    python admin.py revoke <key>
    python admin.py list                                          → licences and today's use
"""
import argparse
import datetime as dt
import secrets

from inkling_server import db, key_hash, today


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("--daily", type=int, default=300, help="AI requests per day")
    r = sub.add_parser("revoke")
    r.add_argument("key")
    sub.add_parser("list")
    args = ap.parse_args()
    con = db()
    if args.cmd == "add":
        key = "INK-" + "-".join(secrets.token_hex(3).upper() for _ in range(4))
        con.execute("INSERT INTO licences VALUES (?, ?, ?, 1, ?)", (key_hash(key), args.name, args.daily, dt.datetime.now().isoformat()))
        con.commit()
        print(key)
    elif args.cmd == "revoke":
        n = con.execute("UPDATE licences SET active = 0 WHERE hash = ?", (key_hash(args.key),)).rowcount
        con.commit()
        print("revoked" if n else "no such key")
    else:
        for name, daily, active, created, req, tin, tout in con.execute(
                "SELECT l.name, l.daily, l.active, l.created, u.requests, u.input_tokens, u.output_tokens FROM licences l "
                "LEFT JOIN usage u ON u.hash = l.hash AND u.day = ?", (today(),)):
            print(f"{'active ' if active else 'revoked'}  {name:40}  {req or 0}/{daily} today  "
                  f"{tin or 0:,} in / {tout or 0:,} out tokens  since {created[:10]}")
    con.close()


if __name__ == "__main__":
    main()
