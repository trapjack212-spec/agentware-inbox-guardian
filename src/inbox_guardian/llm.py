"""Optional LLM planner — Inbox Guardian.

OpenAI-compatible chat-completions client over the standard library only
(urllib). Used ONLY for planning: the LLM proposes a plan; the plan is then
validated against the same policy as the deterministic planner (firewall,
allowlist, tool allowlist, confirmation gate). The LLM never calls tools
directly and never sees unredacted hostile content.

If no key is configured the agent runs the deterministic rule planner at
$0.00 — the full demo works with zero keys.
"""
from __future__ import annotations

import json
import os
import urllib.request
import urllib.error

# Approximate public prices (USD per 1M tokens), used only for the live
# cost display. Documented in AGENT.md; the mock path costs $0.00.
PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "claude-haiku-4-5": (1.00, 5.00),
}


def configured() -> bool:
    return bool(os.environ.get("LLM_API_KEY"))


def estimate_cost_usd(model: str, prompt_chars: int, completion_chars: int) -> float:
    in_p, out_p = PRICES.get(model, (1.00, 3.00))
    return (prompt_chars / 4 / 1_000_000) * in_p + \
           (completion_chars / 4 / 1_000_000) * out_p


def plan_with_llm(system: str, user: str, timeout: int = 30) -> tuple[dict, float]:
    """Ask the LLM for a plan JSON. Returns (plan_dict, cost_usd).

    Raises on any failure; the caller falls back to the deterministic
    planner and logs the failure. The LLM output is never trusted blindly.
    """
    base = os.environ["LLM_BASE_URL"].rstrip("/")
    key = os.environ["LLM_API_KEY"]
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    req = urllib.request.Request(
        base + "/chat/completions", data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LLM HTTP {e.code}: {e.read()[:200]!r}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"LLM request failed: {e}") from e
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    prompt_t = usage.get("prompt_tokens") or len(system + user) // 4
    compl_t = usage.get("completion_tokens") or len(content) // 4
    in_p, out_p = PRICES.get(model, (1.00, 3.00))
    cost = prompt_t / 1_000_000 * in_p + compl_t / 1_000_000 * out_p
    return json.loads(content), cost
