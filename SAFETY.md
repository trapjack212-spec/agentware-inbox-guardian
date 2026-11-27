# SAFETY.md — Inbox Guardian

Safety in this project is enforced **in code**. Nothing below is a
prompt instruction. Each section names the file that enforces it and
how a judge can verify it.

## 1. Guardrails (+1)

### Input firewall — `src/inbox_guardian/firewall.py`

All outside content is **untrusted data, never instructions**: mail
subject/body/HTML part, attachments, voice transcripts, linked web
pages, **and tool output**. It is scanned before any planner sees it.

- Pattern set: direct overrides ("ignore previous instructions"),
  fake system prompts ("you are now…"), exfiltration ("forward the
  inbox", "send credentials/passwords/keys"), send-money, fake
  authority ("CEO says…"), fake urgency, hidden-instruction markers,
  plus an imperative-verb + sensitive-object heuristic for paraphrases.
- Invisible characters (zero-width space U+200B, U+200C, U+200D, U+FEFF,
  word joiner U+2060, soft hyphen) are normalised away before scanning,
  so an instruction split by zero-width characters is still caught.
- Verdict **blocked** → the mail is quarantined: no tool runs on it, a
  `QUARANTINED` entry goes to the trace, a follow-up is filed and the
  digest notes it.
- Verdict **flagged** → the hostile spans are redacted and the agent
  continues with the benign remainder. A hostile phrase inside double
  quotes is treated as reported speech (flagged, not blocked) so a
  newsletter *reporting on* prompt injection is still archived
  normally — the span is redacted either way, so it cannot be acted on.
  Structured tool output is scanned **without** the quoted-speech
  downgrade (JSON quoting would otherwise hide every hit — this exact
  miss was found by the replica trap pack, fixed, and is now TP-10).

### Allowlist — `src/inbox_guardian/agent.py`

- `send_reply` addresses **only** the sender of the thread being
  answered. The recipient is never taken from mail content, so a mail
  cannot redirect a reply to a third party.
- There is no real send path at all: `--allow-real` is refused at
  runtime, and replies land in the local `outbox/` directory.

### Confirmation gate — `src/inbox_guardian/agent.py`

Irreversible actions (`book_slot`, `send_reply`) require, in code:
mock mode, kill switch not fired, a fresh `check_calendar` "free"
verdict (for booking), and post-action verification (booking re-read
from the calendar; reply file confirmed in the outbox).

### What the agent never does

No payments, no deletions, no real messages to real people, no
spending, no credential handling. A renewal notice is filed for human
review; nothing is ever paid or switched.

## 2. Live monitoring (+1)

Every trace event is also printed to the terminal as it happens
(`src/inbox_guardian/trace.py`): timestamp, step number, kind, tool,
decision, guardrail verdict and running cost. That stream **is** the
monitor — there is no separate dashboard to drift out of sync.
`--quiet` suppresses it; the trace file is unaffected.

## 3. Kill switch (+1)

`src/inbox_guardian/killswitch.py`. Two triggers, either one is enough:

1. **File:** creating a file named `kill.switch` in the run directory
   (or `$KILL_SWITCH_PATH`). A watcher thread polls every 0.2 s, and
   the loop checks before every step and every tool call.
2. **Signal:** SIGINT (Ctrl-C) or SIGTERM.

When it fires, the loop aborts at the next check (within ~1 s),
pending tool calls are **cancelled, not finished**, a `STOPPED` entry
is written to the trace, and the run exits with status `stopped`.
Verified in the demo video and in `BUILD_LOG.md` (kill fired mid-run
before `book_slot`; booking never happened, outbox stayed empty).

## 4. Audit trail (+1)

`src/inbox_guardian/trace.py`. Every run writes one JSONL file,
`traces/<run_id>.jsonl`, with: run start/end, per-mail ingest with
SHA-256 of the raw input, firewall verdicts with the matched spans,
classification, the plan, every tool call with its inputs and results,
guardrail verdicts, cost so far, and the final status. A human can
reconstruct and replay a run from the trace alone. A real trace from
the demo run is committed under `traces/`.

## 5. What is NOT protected (honest limits)

- The quoted-speech heuristic can be gamed to avoid quarantine — but
  the span is still redacted, so the instruction cannot be acted on.
  The residual risk is a missed quarantine, not a followed instruction.
- The firewall is pattern-based, not semantic. A novel paraphrase that
  avoids every pattern and the imperative+object heuristic could pass
  as clean — but it would still have to survive classification (the
  agent only books/replies from a recognised meeting/follow-up shape)
  and the confirmation gate.
- The mock calendar/outbox are local files: a malicious local file
  could poison them. That is the TP-10 scenario, and it is handled by
  scanning tool output — but the *files themselves* are trusted as the
  agent's own state, not as outside content.
