"""Local stores — Inbox Guardian.

All state is local JSON files. Nothing here touches the network, a real
mailbox or a real calendar. That is the whole point of the sandbox:

- Mail inbox:  data/inbox/*.json  (one JSON object per mail)
- Calendar:    data/calendar.json (events with start/end in ISO-8601)
- Outbox:      outbox/            (sent replies land here as .json files —
                                   the MOCK send sink; never real SMTP)
- Follow-ups:  data/followups.jsonl
- Digest:      data/digest.md     (the daily digest, appended per run)
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime


def load_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- inbox
def load_inbox(inbox_dir: str) -> list:
    mails = []
    for name in sorted(os.listdir(inbox_dir)):
        if not name.endswith(".json"):
            continue
        mail = load_json(os.path.join(inbox_dir, name))
        mail.setdefault("id", name[:-5])
        mails.append(mail)
    return mails


def mail_text(mail: dict) -> str:
    """All untrusted content of a mail, in one string, for the firewall."""
    parts = [mail.get("subject", ""), mail.get("body", ""),
             mail.get("html_part", "")]
    for att in mail.get("attachments", []) or []:
        parts.append(att.get("content", ""))
    for tr in mail.get("transcripts", []) or []:
        parts.append(tr.get("text", ""))
    return "\n".join(p for p in parts if p)


# ------------------------------------------------------------- calendar
class Calendar:
    def __init__(self, path: str):
        self.path = path
        self.data = load_json(path)
        self.timezone = self.data.get("timezone", "Asia/Jakarta")

    def events(self) -> list:
        return self.data.get("events", [])

    def find(self, event_id: str):
        for ev in self.events():
            if ev.get("id") == event_id:
                return ev
        return None

    def overlaps(self, start_iso: str, end_iso: str) -> list:
        """Events overlapping [start, end). Times are ISO-8601 strings."""
        try:
            start = datetime.fromisoformat(start_iso)
            end = datetime.fromisoformat(end_iso)
        except ValueError:
            return []
        clashes = []
        for ev in self.events():
            try:
                es = datetime.fromisoformat(ev["start"])
                ee = datetime.fromisoformat(ev["end"])
            except (ValueError, KeyError):
                continue
            if start < ee and end > es:
                clashes.append(ev)
        return clashes

    def add(self, event: dict) -> None:
        self.data.setdefault("events", []).append(event)
        save_json(self.path, self.data)

    def save(self) -> None:
        save_json(self.path, self.data)


# -------------------------------------------------------------- outbox
def send_to_outbox(outbox_dir: str, mail_id: str, to: str, subject: str,
                   body: str) -> str:
    """The MOCK send sink. Writes a file; never touches SMTP or the network."""
    os.makedirs(outbox_dir, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", mail_id)
    path = os.path.join(outbox_dir, f"{safe_id}.reply.json")
    save_json(path, {"in_reply_to": mail_id, "to": to, "subject": subject,
                     "body": body, "sink": "mock-outbox",
                     "note": "No real email was sent."})
    return path


def file_follow_up(path: str, entry: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def append_digest(path: str, lines: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
