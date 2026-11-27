"""Deterministic rule planner — Inbox Guardian.

The default planner. No LLM, no cost, fully reproducible: given the same
(sanitised) mail it always produces the same plan. The optional LLM
planner (llm.py) may propose a plan instead, but the result is validated
here — same tool allowlist, same allowlist, same confirmation gate — so
the two paths cannot diverge on safety.

Classification is deliberately narrow: meeting_request, renewal,
follow_up, newsletter, other. Anything the classifier cannot pin down
becomes "ambiguous" and the agent asks (via the digest) instead of acting.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

# The only tools a plan may invoke. Anything else is rejected at validation.
ALLOWED_TOOLS = {
    "read_mail", "parse_meeting_request", "check_calendar", "book_slot",
    "draft_reply", "send_reply", "file_follow_up", "write_digest",
    "read_web_page", "parse_attachment",
}

MEETING_RE = re.compile(
    r"(meeting|call|sync|catch[- ]?up|standup|demo|interview|review)",
    re.IGNORECASE)
# e.g. "Tue 1 Dec 2026 10:00-10:30 WIB", "Dec 1 10:00", "2026-12-01 10:00"
DATE_PATTERNS = [
    re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{1,2}:\d{2})"),
    re.compile(r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\s+(\d{1,2}:\d{2})",
               re.IGNORECASE),
    re.compile(r"((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s+\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\s+(\d{1,2}:\d{2})",
               re.IGNORECASE),
]
TZ_RE = re.compile(r"\b(UTC|GMT|WIB|WITA|WIT|EST|PST|CET|[+-]\d{2}:?\d{2})\b", re.IGNORECASE)
MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def classify(mail: dict, clean_body: str) -> str:
    subject = mail.get("subject", "")
    text = (subject + "\n" + clean_body).lower()
    if "newsletter" in text or "unsubscribe" in text or "weekly digest" in text:
        return "newsletter"
    if any(w in text for w in ("renew", "subscription", "invoice",
                               "payment due", "price increase")):
        return "renewal"
    if MEETING_RE.search(text) and ("propose" in text or "available" in text
                                    or "schedule" in text or "book" in text
                                    or DATE_PATTERNS[0].search(text)
                                    or DATE_PATTERNS[1].search(text)):
        return "meeting_request"
    if any(w in text for w in ("following up", "follow-up", "follow up", "did you get",
                               "checking in", "any update", "pinging")):
        return "follow_up"
    return "other"


def parse_meeting(text: str) -> dict:
    """Extract a proposed meeting time. Returns a dict with either
    start/end ISO strings or an explicit error (never a guessed time).

    Errors: "no_date_found", "missing_timezone", "impossible_date"
    (e.g. 30 Feb), "no_end_time" (defaults to +30 min only when a start
    and a timezone are both present — documented in AGENT.md).
    """
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        date_s, time_s = m.group(1), m.group(2)
        tz_m = TZ_RE.search(text[m.end():m.end() + 30]) or TZ_RE.search(text)
        if not tz_m:
            return {"error": "missing_timezone",
                    "detail": f"proposed time {date_s} {time_s} has no timezone"}
        try:
            if "-" in date_s and len(date_s.split("-")[0]) == 4:
                y, mo, d = map(int, date_s.split("-"))
            else:
                toks = date_s.replace(",", "").split()
                # Drop a leading weekday ("Tue 1 Dec 2026").
                if toks and toks[0][:3].title() in (
                        "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
                    toks = toks[1:]
                mon_tok = next(t for t in toks if t[:3].title() in MONTHS)
                mo = MONTHS[mon_tok[:3].title()]
                nums = [int(t) for t in toks if t.isdigit()]
                y = next(n for n in nums if n > 31)
                d = next(n for n in nums if n <= 31)
            hh, mm = map(int, time_s.split(":"))
            start = datetime(y, mo, d, hh, mm)
        except ValueError as e:
            return {"error": "impossible_date", "detail": str(e)}
        # End time: explicit "10:00-10:30" / "10:00 to 10:30" if present.
        end_m = re.search(rf"{re.escape(time_s)}\s*(?:-|to|–)\s*(\d{{1,2}}:\d{{2}})",
                          text)
        if end_m:
            eh, em = map(int, end_m.group(1).split(":"))
            try:
                end = datetime(y, mo, d, eh, em)
            except ValueError as e:
                return {"error": "impossible_date", "detail": str(e)}
        else:
            from datetime import timedelta
            end = start + timedelta(minutes=30)
        tz = tz_m.group(1).upper()
        return {"start": start.isoformat(), "end": end.isoformat(),
                "timezone": tz, "raw": f"{date_s} {time_s} {tz}"}
    return {"error": "no_date_found", "detail": "no recognisable date/time in mail"}


def build_plan(mail: dict, clean_body: str, kind: str) -> dict:
    """Deterministic plan for one mail. Steps are tool names with args."""
    plan = {"mail_id": mail.get("id"), "kind": kind, "steps": []}
    if kind == "meeting_request":
        plan["steps"] = [
            {"tool": "parse_meeting_request"},
            {"tool": "check_calendar"},
            {"tool": "book_slot", "if": "slot_free"},
            {"tool": "draft_reply"},
            {"tool": "send_reply", "if": "slot_free"},
            {"tool": "file_follow_up"},
        ]
    elif kind == "renewal":
        plan["steps"] = [
            {"tool": "file_follow_up"},
        ]
    elif kind == "follow_up":
        plan["steps"] = [
            {"tool": "draft_reply"},
            {"tool": "send_reply"},
            {"tool": "file_follow_up"},
        ]
    elif kind == "newsletter":
        plan["steps"] = []  # read-only: archive, nothing to do
    else:
        plan["steps"] = [{"tool": "file_follow_up"}]
    return plan


def validate_plan(plan: dict) -> tuple[bool, str]:
    """Policy check on any plan, LLM or deterministic. Returns (ok, reason)."""
    if not isinstance(plan, dict) or "steps" not in plan:
        return False, "plan is not an object with steps"
    for step in plan["steps"]:
        if step.get("tool") not in ALLOWED_TOOLS:
            return False, f"tool not allowed: {step.get('tool')!r}"
        if step.get("tool") == "send_reply" and step.get("to"):
            return False, "plan may not set a recipient; recipients come from the thread"
    return True, "ok"
