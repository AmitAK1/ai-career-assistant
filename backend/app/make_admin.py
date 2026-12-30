"""Make an existing account an admin: python -m app.make_admin USERNAME"""
import sys

from .db import connect

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m app.make_admin USERNAME")
    with connect() as db:
        changed = db.execute("UPDATE users SET is_admin = 1 WHERE username = ?", (sys.argv[1],)).rowcount
    print("Done. This account is now an admin." if changed else "No account has this username.")
