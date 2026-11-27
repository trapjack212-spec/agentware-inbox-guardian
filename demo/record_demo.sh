#!/bin/sh
# Record the two real terminal sessions for the demo video.
# Session A: one full unattended run (trigger to result).
# Session B: kill-switch demo (slow run, kill.switch created mid-run).
# Both are recorded with `script --log-timing` so the video replays the
# REAL output lines at the REAL pacing (compressed 1.6x in the render).
set -eu
ROOT="$(dirname "$0")/.."
cd "$ROOT"
ROOT="$(pwd)"

reset_state() {
  rm -f kill.switch data/digest.md data/followups.jsonl
  rm -rf outbox traces
  mkdir -p outbox traces
  python3 -c "
import json
json.dump({'events':[{'end':'2026-12-01T09:30:00','id':'evt-existing-01','start':'2026-12-01T09:00:00','timezone':'Asia/Jakarta','title':'Team standup'},{'end':'2026-12-01T13:00:00','id':'evt-existing-02','start':'2026-12-01T12:00:00','timezone':'Asia/Jakarta','title':'Lunch with Rani'}],'owner':'demo-user@example.test','timezone':'Asia/Jakarta'}, open('data/calendar.json','w'), indent=2)"
}

echo "=== Session A: full unattended run ==="
reset_state
script --log-timing demo/run-a.timing -qec "./run.sh --step-delay 0.9" demo/run-a.typescript

echo "=== Session B: kill switch ==="
reset_state
script --log-timing demo/run-b.timing -qec "./run.sh --step-delay 1.2" demo/run-b.typescript &
SCRIPT_PID=$!
sleep 4
echo "--- creating kill.switch now ---"
touch kill.switch
wait $SCRIPT_PID
rm -f kill.switch

echo "=== Recorded ==="
ls -la demo/
echo "Session A lines: $(wc -l < demo/run-a.typescript)"
echo "Session B lines: $(wc -l < demo/run-b.typescript)"
