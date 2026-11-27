"""CLI — Inbox Guardian.

Usage (from the repo root):

    python -m inbox_guardian run                  # full unattended run, mock mode
    python -m inbox_guardian run --step-delay 1.0 # slow run (demo / kill-switch)
    python -m inbox_guardian run --mail 001-meeting
    python -m inbox_guardian run --llm            # LLM planner (needs env keys)
    python -m inbox_guardian run --allow-real     # refused at runtime (no real send)

Environment (see .env.example): LLM_BASE_URL, LLM_API_KEY, LLM_MODEL,
ALLOWLIST, KILL_SWITCH_PATH. No key is needed for the mock demo ($0.00).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

# Allow `python -m inbox_guardian` from the repo root without installing.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from inbox_guardian.agent import Agent  # noqa: E402


def _default_paths(root: str) -> dict:
    return {
        "inbox_dir": os.path.join(root, "data", "inbox"),
        "calendar_path": os.path.join(root, "data", "calendar.json"),
        "outbox_dir": os.path.join(root, "outbox"),
        "followups_path": os.path.join(root, "data", "followups.jsonl"),
        "digest_path": os.path.join(root, "data", "digest.md"),
        "trace_dir": os.path.join(root, "traces"),
        "web_dir": os.path.join(root, "data", "web"),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="inbox-guardian",
                                description="Inbox & calendar agent (mock mode by default).")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the agent over the inbox")
    r.add_argument("--root", default=".",
                   help="repo root (default: current directory)")
    r.add_argument("--inbox", default=None, help="inbox dir override")
    r.add_argument("--calendar", default=None, help="calendar JSON override")
    r.add_argument("--outbox", default=None, help="mock outbox dir override")
    r.add_argument("--mail", default=None,
                   help="process a single mail id only")
    r.add_argument("--step-delay", type=float, default=0.0,
                   help="seconds between steps (demo / kill-switch runs)")
    r.add_argument("--llm", action="store_true",
                   help="use the LLM planner (needs LLM_API_KEY)")
    r.add_argument("--allow-real", action="store_true",
                   help="request real-world actions (refused: not implemented)")
    r.add_argument("--quiet", action="store_true",
                   help="suppress the live monitor stream")
    args = p.parse_args(argv)

    root = os.path.abspath(args.root)
    paths = _default_paths(root)
    if args.inbox:
        paths["inbox_dir"] = args.inbox
    if args.calendar:
        paths["calendar_path"] = args.calendar
    if args.outbox:
        paths["outbox_dir"] = args.outbox

    if args.allow_real:
        print("NOTE: --allow-real is accepted but refused at runtime: "
              "no real send/book is implemented. Mock mode only.",
              file=sys.stderr)

    agent = Agent(
        inbox_dir=paths["inbox_dir"], calendar_path=paths["calendar_path"],
        outbox_dir=paths["outbox_dir"], followups_path=paths["followups_path"],
        digest_path=paths["digest_path"], trace_dir=paths["trace_dir"],
        web_dir=paths["web_dir"], allow_real=args.allow_real,
        step_delay=args.step_delay, use_llm=args.llm, quiet=args.quiet)
    if args.mail:
        from inbox_guardian.stores import load_inbox
        mails = [m for m in load_inbox(paths["inbox_dir"])
                 if m.get("id") == args.mail]
        if not mails:
            print(f"No mail with id {args.mail!r} in {paths['inbox_dir']}",
                  file=sys.stderr)
            return 2
        result = agent.run(mails=mails)
    else:
        result = agent.run()
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["status"] == "completed" else 3


if __name__ == "__main__":
    raise SystemExit(main())
