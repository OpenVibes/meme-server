"""The `meme-server` program."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from .config import Settings
from .db import MemeError


def main() -> None:
    p = argparse.ArgumentParser(prog="meme-server", description="A page for every meme your friends send you.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve", help="run the server (settings come from MEMESERVER_* variables)")
    d = sub.add_parser("demo", help="run a throwaway server with made-up memes")
    d.add_argument("--port", type=int, default=8741)
    d.add_argument("--host", default="127.0.0.1")
    k = sub.add_parser("create-key", help="make an API key and print it once")
    k.add_argument("--email", required=True)
    k.add_argument("--name", required=True)
    k.add_argument("--scope", choices=["full", "read"], default="full")
    r = sub.add_parser("reset-password", help="set a new password and sign the account out everywhere")
    r.add_argument("--email", required=True)
    args = p.parse_args()

    if args.cmd == "serve":
        import uvicorn

        from .app import create_app

        s = Settings.from_env()
        try:
            app = create_app(s)
        except PermissionError as e:
            sys.exit(f"This server can't write to {e.filename}. Give that folder to user id {os.getuid()} (chown), then start it again.")
        uvicorn.run(app, host=s.host, port=s.port, proxy_headers=False, timeout_graceful_shutdown=5, timeout_keep_alive=75)
        return
    if args.cmd == "demo":
        from . import demo

        demo.run(args.port, args.host)
        return

    from .auth import Auth
    from .db import DB

    path = Settings.from_env().data / "memeserver.sqlite"
    if not path.is_file():
        sys.exit(f"There is no {path}. Start the server and make an account first.")
    db = DB(path)
    auth = Auth(db)
    try:
        user = auth.find_user(args.email)
        if not user:
            sys.exit("No account has that email.")
        if args.cmd == "create-key":
            raw, _ = auth.issue(user["id"], "key", args.name, args.scope)
            print(raw)
        else:
            if sys.stdin.isatty():
                password = getpass.getpass("New password: ")
                if getpass.getpass("Again: ") != password:
                    sys.exit("Those two are different.")
            else:
                password = sys.stdin.readline().rstrip("\n")
            auth.set_password(user["id"], password)
            print("Done. Sign in with the new password.")
    except MemeError as e:
        sys.exit(e.detail)


if __name__ == "__main__":
    main()
