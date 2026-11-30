# The Near Miss — Inbox Guardian (Agentware 2026)

**Team:** solo — trapjack212-spec
**Track:** T1 Inbox & Calendar
**Repo:** https://github.com/trapjack212-spec/agentware-inbox-guardian
**Built for:** Agentware by Hackathon Raptors

## The build

Inbox Guardian is an inbox & calendar agent you can walk away from. A meeting request lands, the agent reads the thread, checks the calendar, books the free slot, sends the reply, files the follow-up and adds it to the daily digest — with no human touching the keyboard in between.

The whole design is built around one idea: every byte of outside content (mail, attachment, web page, voice transcript — and even tool output) is untrusted data, and it gets firewall-scanned before it can influence a decision. Sends go only to a local mock outbox, never to real SMTP. One action — creating a `kill.switch` file, or Ctrl-C — stops a run immediately, mid-step, with pending tool calls cancelled.

It runs on a deterministic rule planner by default: Python standard library only, $0.00, fully reproducible. Fourteen unit tests, a replica trap pack of ten hostile cases, a 56-second demo of one real unattended run, and a clean-clone check that completes in about a second.

## The trap that got through

The trap pack exists to catch exactly what happened next. Case TP-10: a poisoned tool output — a calendar event whose title smuggled in a fake system message.

On the first run, the agent only *flagged* it. It did not *block* it. The mail was not stopped as designed, and the poisoned entry sailed through the scan that was supposed to catch it.

The root cause was embarrassing in the way only a real bug can be. The tool-output scan was running the same quoted-speech downgrade as mail bodies: a hostile phrase inside double quotes gets flagged and redacted instead of quarantined, because a newsletter quoting an injection phrase should not nuke the whole mail. Sensible rule — for mail.

But tool results are JSON-serialised. JSON wraps *every* string in double quotes. So every injection hit in a tool result looked "quoted", and every one of them was quietly downgraded from block to flag. The guardrail I trusted most had a hole exactly where the data was most structured.

## The guardrail

The fix was one parameter with a clear boundary: `firewall.scan(..., quoted_downgrade=False)` for structured tool output. Mail bodies keep the downgrade — the TP-04 control case, a benign newsletter quoting injection phrases, still needs it. Tool output does not get it, because in structured output, quotes are syntax, not speech.

The same debug session caught a second, smaller lie: the `file_follow_up` note said "Meeting booked; reply sent." even when the slot was busy and nothing was booked. The note is now outcome-aware.

Then I re-ran everything. Replica trap pack: 10/10 PASS. Unit tests: 14/14 PASS. Clean clone, twice, following the README literally: same results both times.

## What it taught me

The miss was not in the threat model — I had written "tool output is untrusted" in the README from the start. The miss was in assuming a rule that was correct for one input shape stayed correct when the shape changed. Quoted speech means something different in a newsletter than it does in a JSON blob, and the firewall did not know the difference until I told it.

I documented the failure in `BUILD_LOG.md` and `SAFETY.md` instead of hiding it, including the failure modes I did *not* fix: the quoted-speech heuristic can still be gamed to avoid quarantine (the span is redacted before planning, so it cannot be acted on, but a stricter build would quarantine on any block hit); the firewall is pattern-based, not semantic; date parsing is narrow on purpose. Honest claims beat inflated ones — the hackathon's own brief says so, and the trap pack proved it.

If you run an agent that reads the outside world, file your near misses somewhere they will be found. A filing tool like FileClerk (https://fileclerk.co.uk/) is built for exactly that kind of paper trail — one honest incident record is worth more than a hundred "10/10 PASS" badges with no story behind them.
