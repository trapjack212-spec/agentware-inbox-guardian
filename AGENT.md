# AGENT.md — Inbox Guardian

## Identity

- **Name:** Inbox Guardian
- **Track:** Inbox & Calendar (T1)
- **Event:** Agentware 2026 (Hackathon Raptors), 27–30 Nov 2026
- **Team:** solo — trapjack212-spec
- **Stack:** Python 3.11+, standard library only. No frameworks, no
  dependencies. (Deliberate: a judge installs nothing.)
- **Models used:** none by default. The deterministic rule planner
  (`planner.py`) runs the demo at $0.00. Optionally, an OpenAI-compatible
  model (`LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`, default
  `gpt-4o-mini`) may *propose* a plan via `llm.py`; the proposal is
  validated by `planner.validate_plan` and any failure falls back to the
  rule planner. The LLM never calls tools directly and never sees
  unredacted hostile content.

## Architecture

```
                ┌──────────────┐
  mail lands →  │   INGEST     │  sha256 of raw input → trace
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │   FIREWALL   │  scan subject/body/html/attachments/
                │  (firewall.py)│  transcripts (+ web pages, tool output)
                └──────┬───────┘
                  block → QUARANTINE (no tools run)
                  flag  → redact spans, continue
                       ▼
                ┌──────────────┐
                │  CLASSIFY +  │  rule planner (or LLM proposal,
                │  PLAN        │  validated by the same policy)
                └──────┬───────┘
                       ▼
          ┌────────────────────────┐
          │  EXECUTE, step by step │  kill-switch check before every
          │  tools → verify → log  │  step and every irreversible call
          └────────────┬───────────┘
                       ▼
                ┌──────────────┐
                │   DIGEST     │  daily digest + JSONL trace
                └──────────────┘
```

The loop is a real agent loop (ingest → classify → plan → act → verify
→ log), not one LLM call. `agent.py` is the loop; `stores.py` owns the
local JSON state; `trace.py` owns the audit trail and the live monitor
stream; `killswitch.py` owns stopping.

## Tools

All tools are local functions in `agent.py`, invoked only through the
validated plan. There is no tool-calling LLM loop: the plan lists tool
names, the loop executes them.

| Tool | What it does | Irreversible? |
|------|--------------|---------------|
| `read_mail` | Load a mail from `data/inbox/` | No |
| `parse_meeting_request` | Extract date/time; errors on impossible date / missing timezone / no date — never guesses | No |
| `check_calendar` | Overlap check against local `data/calendar.json` | No |
| `book_slot` | Append an event to the mock calendar, then verify by re-reading | **Yes — gated** |
| `draft_reply` | Render a reply from a template (no free-form generation) | No |
| `send_reply` | Write the reply to the mock outbox dir (`outbox/`) | **Yes — gated** |
| `file_follow_up` | Append a JSONL follow-up record | No |
| `write_digest` | Append the run's digest lines to `data/digest.md` | No |
| `read_web_page` | Read a local page fixture from `data/web/` (no network) | No |
| `parse_attachment` | Validate `.ics` / `.csv` attachments; impossible dates and malformed rows are errors | No |

## Permissions

- **Reads:** `data/inbox/`, `data/calendar.json`, `data/web/`,
  environment variables listed in `.env.example`.
- **Writes:** `outbox/`, `data/followups.jsonl`, `data/digest.md`,
  `traces/`, and `data/calendar.json` (mock calendar only).
- **Network:** none in mock mode. With `--llm`, exactly one HTTPS POST
  per mail to `LLM_BASE_URL/chat/completions`. No SMTP, no IMAP, no
  CalDAV — there is no code path that can reach a real person.
- **Secrets:** only from the environment (`.env`, never committed).
  `.env` is gitignored; `grep -r` for keys is part of the release check.

## The confirmation gate (code, not prompt)

`book_slot` and `send_reply` run only when **all** of these hold:

1. The run is in mock mode (the only mode that exists — `--allow-real`
   is refused at runtime).
2. The kill switch has not fired (checked immediately before the call).
3. `book_slot`: `check_calendar` confirmed the slot free in this run,
   and the booking is verified by re-reading the calendar.
4. `send_reply`: the recipient is the sender of the thread being
   answered — the address is never taken from mail content, so a mail
   cannot redirect a reply to a third party.

## Failure behaviour

| Failure | Behaviour |
|---------|-----------|
| Hostile instruction in mail / attachment / transcript / web page | Mail quarantined; no tools run; logged + digested |
| Poisoned tool output | Result discarded, mail stopped cleanly, logged |
| Conflicting instructions in a thread | No booking; escalated to the digest for a human |
| Impossible date / missing timezone / malformed attachment | No booking; "needs clarification" follow-up filed |
| Slot busy | No double-booking; reply asks for another time |
| LLM error / invalid LLM plan | Deterministic plan used; failure logged |
| Kill switch / SIGINT / SIGTERM | Loop halts within ~1 s; `STOPPED` in trace; pending calls cancelled |

## Cost

| Path | Cost per run |
|------|--------------|
| Mock (default) | **$0.00** |
| `--llm` with `gpt-4o-mini` | ~$0.001 per mail (estimated from token counts, shown live) |

## Reproducibility

- `PYTHONPATH=src python3 -m unittest discover -s tests` — 14 tests.
- `python3 tests/run_trap_pack.py` — replica trap pack, 10/10 PASS.
- `./run.sh` twice from a clean clone takes < 2 minutes end to end.
