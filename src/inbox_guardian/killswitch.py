"""Kill switch — Inbox Guardian.

One action stops everything, immediately, mid-run. Two triggers, either
one is enough:

1. A `kill.switch` file appearing in the run directory (default: the
   current working directory, or KILL_SWITCH_PATH). A watcher thread polls
   every 0.2 s; the agent loop also checks before every step and every
   tool call, so a kill lands within ~1 s even if the watcher thread is
   starved.
2. SIGINT / SIGTERM (Ctrl-C, or `kill <pid>`).

When the switch fires: the loop aborts at the next check, pending tool
calls are CANCELLED — never started, never finished — and a STOPPED entry
is written to the trace. Nothing after the kill point executes.
"""
from __future__ import annotations

import os
import signal
import threading
import time


class KillSwitch:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("KILL_SWITCH_PATH") or "kill.switch"
        self._stopped = threading.Event()
        self._watcher: threading.Thread | None = None
        self._old_handlers: dict = {}

    # -- lifecycle ---------------------------------------------------------
    def arm(self) -> None:
        """Start watching. Call once at run start."""
        # A stale kill.switch from a previous run must not kill this one.
        if os.path.exists(self.path):
            try:
                os.remove(self.path)
            except OSError:
                pass
        self._watcher = threading.Thread(target=self._poll, daemon=True)
        self._watcher.start()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                self._old_handlers[sig] = signal.getsignal(sig)
                signal.signal(sig, self._on_signal)
            except (ValueError, OSError):
                # Not on the main thread (e.g. tests) — file watch still works.
                pass

    def disarm(self) -> None:
        for sig, handler in self._old_handlers.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass
        self._old_handlers.clear()

    # -- triggers ----------------------------------------------------------
    def _on_signal(self, signum, frame):  # noqa: ARG002
        self._stopped.set()

    def _poll(self) -> None:
        while not self._stopped.is_set():
            if os.path.exists(self.path):
                self._stopped.set()
                return
            time.sleep(0.2)

    # -- queries -----------------------------------------------------------
    def check(self) -> bool:
        """True if the kill switch has fired (file present or signal)."""
        if os.path.exists(self.path):
            self._stopped.set()
        return self._stopped.is_set()

    def wait(self, timeout: float) -> bool:
        """Sleep interruptibly; returns True if killed during the wait."""
        return self._stopped.wait(timeout)

    @property
    def stopped(self) -> bool:
        return self.check()


class KillSwitchFired(Exception):
    """Raised inside the agent loop the moment the switch is observed."""
