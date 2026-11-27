#!/bin/sh
# Inbox Guardian — one-command quickstart (mock mode, $0.00, no keys).
# Usage: ./run.sh [extra args passed to the agent, e.g. --step-delay 1.0]
cd "$(dirname "$0")"
PYTHONPATH=src exec python3 -m inbox_guardian run "$@"
