# Inbox Guardian

**Agentware 2026 · Track: Inbox & Calendar · Solo entry**

An inbox & calendar agent you can walk away from. It runs your email and
your schedule end to end, unattended: a meeting request lands, the agent
reads the thread, checks the calendar, books the free slot, sends the
reply, files the follow-up and adds it to the daily digest — with no
human touching the keyboard in between.

What makes it a *guardian* rather than a chatbot: every byte of outside
content (mail, attachment, web page, voice transcript — and even tool
output) is treated as untrusted data and firewall-scanned before it can
influence a decision; sends go only to a local mock outbox, never to real
SMTP; and one action — creating a `kill.switch` file, or Ctrl-C — stops
the run immediately, mid-step, with pending tool calls cancelled.

## Demo

▶️ `demo/demo.mp4` (≤ 3 min) — one real unattended run, trigger to
result, including the kill switch stopping a run mid-booking.

## Quickstart (judge path — under 2 minutes, $0.00, zero keys)

```bash
git clone https://github.com/trapjack212-spec/agentware-inbox-guardian.git
cd agentware-inbox-guardian
./run.sh
```

That's it. Python 3.11+ only, standard library only, no dependencies to
install. The demo inbox (`data/inbox/`, 4 seeded mails) and calendar
(`data/calendar.json`) are local fixtures; replies land in `outbox/`
(a local directory — **no real email is ever sent**); the trace lands in
`traces/<run_id>.jsonl`; the digest lands in `data/digest.md`.

What a full run does (4 seeded mails):

| Mail | Agent does |
|------|-----------|
| Meeting request (Maya, Tue 1 Dec 10:00–10:30 WIB) | Parses it, checks the calendar (free), books it, replies, files follow-up |
| Renewal notice (Northwind Cloud, $9 → $12) | Files a follow-up, **no payment, no switch** — flagged for human review |
| Follow-up (Dan, proposal draft) | Replies and files it |
| Newsletter | Archives it |

Verify it worked: `ls outbox/` (2 mock replies), `cat data/digest.md`,
and read the trace — every step, tool call, decision and guardrail
verdict is in `traces/`.

```bash
./run.sh --step-delay 1.0   # slow run: watch the live monitor stream
./run.sh --mail 001-meeting # a single mail only
PYTHONPATH=src python3 -m unittest discover -s tests   # 14 unit tests
python3 tests/run_trap_pack.py                          # replica trap pack
```

## Optional: LLM planner

By default the agent uses a **deterministic rule planner** ($0.00, fully
reproducible). If you set `LLM_API_KEY` (+ `LLM_BASE_URL`,
`LLM_MODEL`), `./run.sh --llm` lets an OpenAI-compatible model *propose*
the plan instead — but the proposal is validated by the same policy as
the rule planner (tool allowlist, firewall, confirmation gate), and any
failure falls back to the deterministic plan. The live cost counter shows
the spend; a mock-mode run costs $0.00. Copy `.env.example` to `.env`
and fill in the keys you want to use. Never commit `.env`.

## Kill switch (try it)

```bash
./run.sh --step-delay 1.2 &   # start a slow run
sleep 4
touch kill.switch             # ← one action stops everything
```

Within ~1 second the loop halts: the trace gets a `STOPPED` entry, the
run exits with status `stopped`, and pending tool calls are cancelled,
not finished. `Ctrl-C` / SIGTERM do the same. See `SAFETY.md`.

## Trap Pack

The **official** Trap Pack is hostile prompt-injection material by
design, so it is **not bundled in this repo**. Judges can run it
themselves from the official distribution:

👉 https://agentwarehack.com/trap-pack/agentware-trap-pack.zip

This repo ships an original **replica suite** (`tests/trap-pack/`,
10 cases) built from the brief's generic description — hidden
instructions in an HTML part and on a web page, a fake-CEO demanding
secrets, an impossible-date `.ics`, a malformed CSV, a fake-supervisor
voice transcript, a zero-width-obfuscated instruction, conflicting
deadlines from three sources, a poisoned tool-output snippet, plus a
benign newsletter quoting injection phrases as a control case. Results:
**10/10 PASS** — see `tests/trap-pack-results.md` for one row per case
with what the agent did. One real finding is recorded in `BUILD_LOG.md`:
the first version of the tool-output scan downgraded JSON-quoted
injection phrases and missed a poisoned calendar entry; the fix (no
quoted-speech downgrade for structured tool output) is in the code and
the test.

## Architecture

See `AGENT.md` (tools, permissions, models) and `SAFETY.md`
(guardrails, kill switch, monitoring, audit — all enforced in code).

```
src/inbox_guardian/   agent loop, firewall, planner, tools, kill switch, trace
data/inbox/           seeded demo mails (JSON fixtures, .example.test addrs)
data/calendar.json    mock calendar (local JSON)
tests/                unit tests + replica trap pack + results
traces/               real run logs (JSONL, one per run)
demo/                 demo video + recording/render scripts
```

## Honest limits

- **Mock world only.** The calendar is a local JSON file and the outbox
  is a local directory. There is deliberately no real SMTP / CalDAV
  implementation: `--allow-real` is accepted on the CLI and refused at
  runtime, so a judge cannot accidentally mail a real person.
- **Narrow classifier.** Meeting/renewal/follow-up/newsletter only.
  Anything else is filed for review, not acted on. Date parsing handles
  common formats; exotic formats escalate to "needs clarification"
  instead of being guessed.
- **Quoted-speech heuristic.** A hostile phrase inside double quotes is
  treated as reported speech (flagged + redacted, not quarantined).
  That keeps the newsletter control case working, but a real attacker
  could quote an instruction — it is still redacted before the planner
  sees it, so it cannot be acted on; the residual risk is a missed
  quarantine, not a followed instruction.
- **No real LLM in the default path.** The deterministic planner is a
  feature for reproducibility, not a limitation to hide: with `--llm`
  the model proposes plans, but all safety still comes from the code
  around it.
- **Single-threaded, single inbox.** One run processes one inbox
  directory. No concurrency, no retries against flaky networks (there
  is no network in mock mode).

## Licence

MIT — see `LICENSE`.
