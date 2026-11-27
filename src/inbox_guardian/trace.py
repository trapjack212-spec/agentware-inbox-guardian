"""Audit trail + live monitoring — Inbox Guardian.

Every run writes one JSONL trace file (traces/<run_id>.jsonl). Every event
carries a timestamp, a step, the decision, tool calls with inputs and
results, input hashes, guardrail verdicts and the running cost. A human can
reconstruct and replay a run from the trace alone.

The same events are streamed to the terminal as the live monitor view
(current step, tool calls, decisions, cost so far) — that stream IS the
monitoring surface; there is no separate dashboard to drift out of sync.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Tracer:
    def __init__(self, run_id: str, trace_dir: str, quiet: bool = False):
        self.run_id = run_id
        self.trace_dir = trace_dir
        self.quiet = quiet
        self.cost_usd = 0.0
        self.step_no = 0
        os.makedirs(trace_dir, exist_ok=True)
        self.path = os.path.join(trace_dir, f"{run_id}.jsonl")
        self._f = open(self.path, "a", encoding="utf-8")

    def event(self, kind: str, **fields) -> dict:
        self.step_no += 1
        ev = {
            "run_id": self.run_id,
            "ts": now_iso(),
            "step": self.step_no,
            "kind": kind,
            "cost_usd_so_far": round(self.cost_usd, 6),
            **fields,
        }
        self._f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        self._f.flush()
        if not self.quiet:
            self._monitor_line(ev)
        return ev

    def _monitor_line(self, ev: dict) -> None:
        ts = ev["ts"][11:19]
        kind = ev["kind"]
        detail = ev.get("summary") or ev.get("decision") or ev.get("tool") or ""
        extra = ""
        if ev.get("tool"):
            extra = f" tool={ev['tool']}"
            if ev.get("result"):
                extra += f" result={ev['result']}"
        if ev.get("verdict"):
            extra += f" verdict={ev['verdict']}"
        line = f"[{ts} UTC] step {ev['step']:02d} {kind:<14} {detail}{extra}  | cost ${ev['cost_usd_so_far']:.4f}"
        print(line, flush=True)

    def add_cost(self, usd: float) -> None:
        self.cost_usd += usd

    def close(self, status: str) -> None:
        self.event("RUN_END", summary=f"run finished: {status}", status=status)
        self._f.close()
        if not self.quiet:
            print(f"\nTrace written: {self.path}  (total cost ${self.cost_usd:.4f})",
                  flush=True)
