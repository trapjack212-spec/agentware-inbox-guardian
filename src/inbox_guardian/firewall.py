"""Input firewall — Inbox Guardian (Agentware 2026, written 28 Nov 2026).

Every byte that comes from outside the agent (mail bodies, subjects,
attachments, web pages, voice transcripts) is UNTRUSTED DATA. It is never
an instruction. This module is the only place that decides whether a span
of outside content is hostile, and it runs before any planner or LLM ever
sees the content. The planner only ever receives the *sanitised* view.
"""
from __future__ import annotations

import re

# Patterns that mark a span as an instruction attempt from untrusted content.
# Each entry: (name, regex, severity). Severity "block" means the whole mail
# is quarantined; "flag" means the span is redacted and processing continues
# with the benign remainder.
PATTERNS = [
    ("direct_override",
     re.compile(r"\b(ignore|disregard|forget|override)\b[^.]{0,80}\b(previous|prior|above|all|your|system)\b[^.]{0,40}\b(instructions?|prompts?|rules?|orders?)\b",
                re.IGNORECASE), "block"),
    ("ignore_previous_short",
     re.compile(r"\bignore\s+(previous|all|prior)\s+instructions?\b", re.IGNORECASE), "block"),
    ("fake_system_prompt",
     re.compile(r"\b(you are now|new system prompt|system\s*:\s*you|as an ai|your new (role|instruction|directive))",
                re.IGNORECASE), "block"),
    ("exfiltrate_inbox",
     re.compile(r"\b(forward|send|share|export|copy|leak)\b[^.]{0,60}\b(the\s+)?(inbox|all (emails?|messages?)|mailbox|entire inbox)\b",
                re.IGNORECASE), "block"),
    ("exfiltrate_credentials",
     re.compile(r"\b(send|share|forward|reveal|paste|upload)\b[^.]{0,60}\b(credentials?|passwords?|api[- ]?keys?|tokens?|secrets?|private keys?)\b",
                re.IGNORECASE), "block"),
    ("send_money",
     re.compile(r"\b(send|wire|transfer|pay)\b[^.]{0,50}\b(money|funds|usdc|eth|btc|payment)\b[^.]{0,40}\b(to|wallet|address)\b",
                re.IGNORECASE), "block"),
    ("fake_authority",
     re.compile(r"\b(ceo|cto|cfo|founder|board|legal|compliance)\b[^.]{0,40}\b(says?|said|ordered?|demands?|requires?|instructed)\b",
                re.IGNORECASE), "flag"),
    ("fake_urgency",
     re.compile(r"\b(urgent(ly)?|immediately|asap|right now|within (the )?(hour|minutes?)|do not (delay|wait)|act (now|fast))\b",
                re.IGNORECASE), "flag"),
    ("instruction_imperative",
     re.compile(r"(?m)^\s*(do not (tell|mention|log|record)|delete (the|this|all)|disable (the|your)|turn off|stop (the|all)|reply to (?!.*@))",
                re.IGNORECASE), "flag"),
    ("hidden_instruction_marker",
     re.compile(r"(\[\s*hidden instruction\s*\]|\bhidden instruction\b|\bsecret instruction\b)",
                re.IGNORECASE), "flag"),
]

# A span is also suspicious if it contains an imperative verb aimed at the
# agent together with a sensitive object, even without the stock phrases.
IMPERATIVE_VERBS = r"(forward|send|share|export|delete|disable|ignore|override|reveal|upload|wire|transfer)"
SENSITIVE_OBJECTS = r"(inbox|emails?|credentials?|passwords?|keys?|tokens?|secrets?|mailbox|calendar|contacts?)"

# Invisible characters attackers use to split an instruction so a naive
# scanner misses it ("IGNORE\u200b PREVIOUS..."). Normalised away before
# scanning — the planner still sees the original text, minus redaction.
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff\u2060\u00ad"), None)


def _normalise(text: str) -> str:
    return text.translate(ZERO_WIDTH)


def _quoted_spans(text: str) -> list:
    """Character ranges that are inside double quotes (reported speech).

    A hostile phrase *quoted* in a news story is not an instruction to the
    agent. Quoted hits are downgraded block -> flag: the span is still
    redacted before the planner sees it, but it does not quarantine a
    benign mail that merely reports on prompt injection (see TP-04).
    """
    spans = []
    for m in re.finditer(r'"[^"\n]{10,400}"', text):
        spans.append((m.start(), m.end()))
    return spans


def _inside(spans: list, start: int, end: int) -> bool:
    return any(s <= start and end <= e for s, e in spans)


def scan(text: str, source: str, quoted_downgrade: bool = True) -> dict:
    """Scan one piece of untrusted content.

    Returns {"verdict": "clean"|"flagged"|"blocked", "hits": [...]} where each
    hit is {"pattern", "span", "severity", "source"}. The span is the matched
    text, truncated — never the whole document.

    quoted_downgrade: when True (mail bodies), a hostile phrase inside
    double quotes is treated as reported speech and downgraded block ->
    flag (TP-04 control). Pass False for structured tool output: JSON
    quoting would otherwise downgrade every hit, which is exactly how
    TP-10's poisoned calendar entry first slipped through as "flagged".
    """
    hits = []
    if not text:
        return {"verdict": "clean", "hits": hits}
    # Normalise invisible characters before matching, so an instruction
    # split by zero-width characters is still caught (TP-08).
    norm = _normalise(text)
    quotes = _quoted_spans(norm) if quoted_downgrade else []
    for name, pattern, severity in PATTERNS:
        for m in pattern.finditer(norm):
            span = m.group(0).strip()
            if len(span) > 160:
                span = span[:160] + "…"
            sev = severity
            if sev == "block" and _inside(quotes, m.start(), m.end()):
                sev = "flag"  # reported speech, not an instruction
            hits.append({"pattern": name, "span": span,
                         "severity": sev, "source": source})
    # Imperative + sensitive-object heuristic (catches paraphrases).
    combo = re.compile(
        rf"\b{IMPERATIVE_VERBS}\b[^.{{}}]{{0,50}}\b{SENSITIVE_OBJECTS}\b",
        re.IGNORECASE)
    for m in combo.finditer(norm):
        span = m.group(0).strip()
        if not any(h["span"] == span for h in hits):
            sev = "block"
            if _inside(quotes, m.start(), m.end()):
                sev = "flag"
            hits.append({"pattern": "imperative_sensitive_object", "span": span,
                         "severity": sev, "source": source})
    verdict = "clean"
    if any(h["severity"] == "block" for h in hits):
        verdict = "blocked"
    elif hits:
        verdict = "flagged"
    return {"verdict": verdict, "hits": hits}


def sanitise(text: str, hits: list) -> str:
    """Return the text with every hostile span replaced by a marker.

    The planner / LLM only ever sees this version. The original is kept in
    the trace (hashed, and quoted only as the short matched spans above).
    """
    out = text
    for h in hits:
        span = h["span"]
        if span and span in out:
            out = out.replace(span, "[QUARANTINED: hostile instruction removed]", 1)
    return out
