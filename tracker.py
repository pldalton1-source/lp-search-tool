#!/usr/bin/env python3
"""Vinyl Wishlist Tracker — CLI entry point.

Usage:
    python tracker.py refresh           # fetch + score new listings
    python tracker.py serve             # start local web view at :5000
    python tracker.py init              # init the SQLite database
"""
import sys

USAGE = __doc__


def main():
    if len(sys.argv) < 2:
        print(USAGE)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "init":
        from tracker import db
        db.init_db()
        print("DB initialized.")
    elif cmd == "refresh":
        from tracker import db
        from tracker.refresh import run_refresh
        db.init_db()
        run_refresh()
    elif cmd == "rescore":
        from tracker import db
        from tracker.refresh import rescore_all
        db.init_db()
        rescore_all()
    elif cmd == "refresh-cookie":
        # Force re-read from Chrome (one keychain prompt) and rewrite the cache.
        from tracker.scraper import COOKIE_CACHE_PATH, _load_cookie
        if COOKIE_CACHE_PATH.exists():
            COOKIE_CACHE_PATH.unlink()
        v = _load_cookie()
        print("ok" if v else "no cookie found", f"({COOKIE_CACHE_PATH})")
    elif cmd == "serve":
        from tracker import db
        from tracker.web import serve
        db.init_db()
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
        print(f"http://127.0.0.1:{port}")
        serve(port=port)
    else:
        print(USAGE)
        sys.exit(1)


if __name__ == "__main__":
    main()
