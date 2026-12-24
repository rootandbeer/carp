#!/usr/bin/env python3
"""Extract Firefox cookies.sqlite to the shared data directory periodically."""
import glob
import os
import sqlite3
import time

PROFILE_GLOB = "/config/.mozilla/firefox/*.default*"
OUTPUT = os.environ.get("CARP_COOKIES_OUT", "/opt/carp-data/cookies.sqlite")
INTERVAL = 30


def find_cookies_db():
    for profile_dir in glob.glob(PROFILE_GLOB):
        path = os.path.join(profile_dir, "cookies.sqlite")
        if os.path.isfile(path):
            return path
    return None


def backup_db(src, dst):
    tmp = dst + ".tmp"
    try:
        src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
        dst_conn = sqlite3.connect(tmp)
        src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()
        os.replace(tmp, dst)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def main():
    while True:
        db_path = find_cookies_db()
        if db_path:
            backup_db(db_path, OUTPUT)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
