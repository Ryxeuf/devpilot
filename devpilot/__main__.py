"""Bootstrap CLI. No agent execution or publication."""
import argparse
import json
import shutil
import sys
from pathlib import Path
from .ticket import validate

def main():
    parser = argparse.ArgumentParser(prog="devpilot")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    check = sub.add_parser("validate")
    check.add_argument("ticket", type=Path)
    args = parser.parse_args()
    if args.command == "doctor":
        tools = {name: shutil.which(name) for name in ("git", "opencode", "ollama", "gh")}
        print(json.dumps({"python": sys.version.split()[0], "executables": tools,
                          "execution_enabled": False}, indent=2))
        return 0 if all(tools[name] for name in ("git", "opencode", "ollama")) else 1
    try:
        if args.ticket.stat().st_size > 256_000:
            raise ValueError("ticket exceeds size limit")
        ticket = validate(json.loads(args.ticket.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(f"Invalid ticket: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"id": ticket["id"], "status": "valid", "execution_enabled": False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
