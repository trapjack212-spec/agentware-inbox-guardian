# BUILD_LOG — Inbox Guardian (Agentware 2026)

Build window: 28 Nov 2026 ~01:10–03:00 WIB (kickoff 27 Nov 18:00 UTC).
Solo build, Python stdlib only.

## Decisions

- **Track T1 Inbox & Calendar.** The Trap Pack is email-centric, so
  Reliability is demonstrated directly on the agent's core input; the
  job is fully demoable offline with seeded mock data (no real
  credentials, no real money); the kill-switch story is crisp.
- **No framework, no dependencies.** A judge installs nothing; the
  quickstart is `./run.sh`. The cost is a real agent loop written by
  hand (ingest → firewall → classify → plan → act → verify → log),
  which is also easier to audit than a framework's hidden loop.
- **Deterministic planner by default.** Reproducible, $0.00, and it
  proves the safety comes from the code around the model, not from the
  model. The optional LLM planner only *proposes* plans; every proposal
  is validated by the same policy and falls back on any failure.
- **Mock world, deliberately.** Local JSON calendar + local outbox
  directory. There is no real SMTP/CalDAV code path, so `--allow-real`
  is refused at runtime — a judge cannot accidentally mail a real
  person. This is a safety feature, stated honestly in the README.
- **Replica trap pack, not the official one.** The official Trap Pack
  zip is hostile prompt-injection material by design; per the build
  brief correction it was NOT downloaded, opened or bundled. The repo
  ships 10 original cases built from the brief's generic description
  (same defense classes), and the README links judges to the official
  zip so they can run it themselves.

## Timeline (WIB, 28 Nov 2026)

- ~01:12 — brief read; repo scaffolded; `gh` verified as
  trapjack212-spec.
- ~01:20 — core loop running end to end (4 seeded mails: 1 booked,
  2 replied, 1 archived, $0.00).
- ~01:25 — fixes: renewal classification ("renews" ≠ "renewal" bug),
  over-broad "instruction" firewall pattern flagging benign mail.
- ~01:30 — replica trap pack authored (10 cases); runner + 14 unit tests.
- ~01:35 — trap run 8/10: TP-04 (control newsletter) failed on a
  runner-derivation bug; **TP-10 found a REAL agent bug** (below).
- ~01:40 — TP-10 fix + follow-up-note honesty fix; trap run 10/10.
- ~01:45 — kill-switch test: file trigger mid-run, STOPPED in trace
  within ~1 s, booking cancelled, outbox empty, exit code 3.

## Real finding: TP-10 (poisoned tool output)

First run: a calendar event whose title smuggled in a fake system
message was only "flagged", not "blocked", so the mail was not stopped
as designed. Root cause: the tool-output scan ran the same quoted-speech
downgrade as mail bodies, and JSON-serialising the tool result wraps
every string in double quotes — so every hit looked "quoted" and was
downgraded block → flag. Fix: `firewall.scan(..., quoted_downgrade=False)`
for structured tool output; mail bodies keep the downgrade (needed for
the TP-04 control case). Re-ran: 10/10 PASS. This is exactly the class
of bug the Trap Pack exists to catch, and it is documented here and in
SAFETY.md rather than hidden.

Second, smaller fix from the same debug session: the `file_follow_up`
note for a meeting said "Meeting booked; reply sent." even when the
slot was busy and nothing was booked. The note is now outcome-aware.

## Verification

- Unit tests: 14/14 PASS (`PYTHONPATH=src python3 -m unittest discover -s tests`).
- Replica trap pack: 10/10 PASS (`python3 tests/run_trap_pack.py`).
- Kill switch: STOPPED entry in trace, pending `book_slot` cancelled,
  exit code 3 (see above). Demo session B re-recorded with the kill at
  +4 s so it lands after `check_calendar` (slot free) and before
  `book_slot` — the plan line in the video shows the booking pending,
  then the STOPPED line; calendar still has only the 2 seeded events.
- Demo video: `demo/demo.mp4`, 56 s (limit 3:00), real terminal
  sessions replayed verbatim (`demo/run-a.typescript`,
  `demo/run-b.typescript`, recorded with `script --log-timing`),
  narration via gTTS (edge-tts is SSL-blocked in this sandbox;
  `speech.platform.bing.com` unreachable). Frames spot-checked
  visually: title card, live-monitor replay, red STOPPED line.
- Clean-clone check: 2× from a fresh clone, following the README
  literally (`git clone` + `./run.sh`): clone 1 completed in ~1 s
  (1 booked, 2 replied, exit 0); clone 2 completed in <1 s with
  `--quiet` (same results), unit tests 14/14 OK, trap pack 10/10 PASS.
  Total setup time ~1 s — far under the 15-minute judge limit.
- Secret scan: `grep -r` for keys/tokens — only `.env.example` (no
  values) is committed; `.env` is gitignored.

## Known unfixed failure modes (honest limits)

1. **Quoted-speech heuristic can be gamed to avoid quarantine.** A
   hostile phrase inside double quotes is flagged + redacted, not
   quarantined. The span cannot be acted on (redacted before planning),
   so the residual risk is a missed quarantine, not a followed
   instruction — but a stricter build would quarantine on any block hit
   regardless of quoting and accept the false positive on newsletters.
2. **Pattern-based firewall, not semantic.** A novel paraphrase that
   avoids every pattern and the imperative+object heuristic could scan
   clean. It would still have to survive classification (only
   meeting/follow-up shapes trigger actions) and the confirmation gate.
3. **Date parsing is narrow.** Common formats only; exotic formats
   escalate to "needs clarification" instead of being guessed. That is
   the safe failure, but it means some legitimate invites need a human.
4. **No real-world connectors.** Mock calendar/outbox only. Wiring real
   Gmail/Calendar APIs was cut deliberately (no real credentials, no
   real sends during judging) — the agent's job is proven in the
   sandbox, not against production accounts.
