from __future__ import annotations
import argparse
import getpass
from backend.app.auth import create_user, initialize, reset_password
from backend.app.config import PROJECT_ROOT

def main() -> None:
    parser = argparse.ArgumentParser(description="Manage ToistoKone learner accounts")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("create", "reset-password"):
        item = commands.add_parser(command); item.add_argument("username"); item.add_argument("password", nargs="?", help="optional; omit to enter securely")
    args = parser.parse_args(); path = PROJECT_ROOT / "data" / "accounts.sqlite"; initialize(path)
    password = args.password or getpass.getpass("Password: ")
    if args.command == "create": print(f"Created user {create_user(path, args.username, password).username}.")
    else: reset_password(path, args.username, password); print(f"Reset password for {args.username}.")
if __name__ == "__main__": main()
