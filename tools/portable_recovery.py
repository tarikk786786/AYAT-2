"""Explicit local recovery CLI. Run from the AYAT source directory."""
from __future__ import annotations

import argparse
import getpass
import json
import warnings

from core import backup_manager


def _secret(prompt):
    # Never allow getpass to fall back to echoed input.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def main(argv=None):
    parser = argparse.ArgumentParser(description="AYAT portable recovery (personal data only)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="Create a passphrase-protected personal-data archive")
    for name in ("validate", "restore"):
        command = commands.add_parser(name)
        command.add_argument("path", help="Path to the .ayatportable archive")
    args = parser.parse_args(argv)
    try:
        passphrase = _secret("Recovery passphrase (12–256 characters): ")
        if args.command == "create":
            if passphrase != _secret("Confirm recovery passphrase: "):
                print("Passphrases do not match.")
                return 1
            result = backup_manager.create_backup("portable", passphrase=passphrase)
        elif args.command == "validate":
            result = backup_manager.validate_backup(args.path, passphrase=passphrase)
        else:
            check = backup_manager.validate_backup(args.path, passphrase=passphrase)
            if not check.get("ok"):
                print(json.dumps(check, ensure_ascii=False))
                return 1
            if input("Close other AYAT instances. Type RESTORE to replace the listed personal data: ") != "RESTORE":
                print("Restore cancelled.")
                return 1
            result = backup_manager.restore_backup(args.path, passphrase=passphrase)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Recovery cancelled; a non-echoing terminal is required.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
