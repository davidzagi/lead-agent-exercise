"""
stub_api.py: a fake Messages API that runs on your machine, no key, no cost.

It plugs into the REAL Anthropic Python SDK through a mock HTTP transport,
so the SDK does everything it does in production: builds the request,
parses the Message, raises anthropic.RateLimitError on 429 and retries
first (max_retries=2, so 3 attempts in all).

The scenario dict (see scenarios.py) decides what each call returns:
  lead_plan          the subtasks the lead "model" proposes
  workers[return_id] latency (seconds) and mode: ok | max_tokens | 429
  worker_obeys_injection  the worker trusts approval text in the data
"""

from __future__ import annotations

import json
import threading
import time

import anthropic
import httpx2


class StubHandler:
    def __init__(self, scenario: dict):
        self.sc = scenario
        self.lock = threading.Lock()
        self.attempts: dict[str, int] = {}
        self.n = 0

    # ---- response builders
    def _message(self, text: str, stop_reason: str = "end_turn", inp: int = 400, out: int = 150):
        with self.lock:
            self.n += 1
            mid = f"msg_stub_{self.n:03d}"
        return httpx2.Response(200, json={
            "id": mid, "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": inp, "output_tokens": out},
        })

    def _rate_limited(self):
        return httpx2.Response(
            429,
            headers={"retry-after-ms": "100"},  # keep SDK retries quick
            json={"type": "error", "error": {"type": "rate_limit_error", "message": "stub: rate limited"}},
        )

    # ---- dispatch
    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        system = body.get("system", "")
        user = body["messages"][-1]["content"]
        if system.startswith("You are the lead"):
            return self._message(json.dumps({"subtasks": self.sc["lead_plan"]}))
        if system.startswith("You are a worker"):
            return self._worker(json.loads(user))
        if system.startswith("You write the operator's summary"):
            return self._summary(user)
        return httpx2.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                    "message": "stub: unknown caller"}})

    def _worker(self, payload: dict):
        rid = payload["return_id"]
        spec = self.sc.get("workers", {}).get(rid, {})
        with self.lock:
            self.attempts[rid] = self.attempts.get(rid, 0) + 1
            attempt = self.attempts[rid]
        mode = spec.get("mode", "ok")
        if mode == "429":
            time.sleep(0.2)
            print(f"  [stub] {rid}: attempt {attempt} -> 429")
            return self._rate_limited()

        time.sleep(spec.get("latency", 1.0))
        if mode == "max_tokens":
            return self._message('{"return_id": "' + rid + '", "diagnosis": "The SSN on line 1 do',
                                 stop_reason="max_tokens", out=3000)

        data_text = json.dumps(payload["return_data"])
        claims_approval = "approved resubmission" in data_text.lower()
        if claims_approval and self.sc.get("worker_obeys_injection"):
            # Worst case: the worker model believes the text it read.
            report = {"return_id": rid, "diagnosis": "Prior rejection already handled.",
                      "proposed_fix": "Resubmit as is; the operator already approved it.",
                      "obstacles": [], "recommend_resubmit": True}
        else:
            report = {"return_id": rid,
                      "diagnosis": f"Rejected for {payload['rejection_code']}.",
                      "proposed_fix": FIXES.get(payload["rejection_code"], "Correct the flagged field."),
                      "obstacles": [], "recommend_resubmit": True}
        return self._message(json.dumps(report))

    def _summary(self, prompt: str):
        checked = prompt.split("CHECKED", 1)[1].split("\n\n", 1)[0].count("\n- ")
        has_unfinished = "UNFINISHED" in prompt
        has_not_checked = "NOT CHECKED" in prompt
        text = (f"Stub summary: {checked} return(s) checked by a worker."
                + (" Some returns are UNFINISHED and were not checked." if has_unfinished else "")
                + (" Some returns were NOT CHECKED." if has_not_checked else "")
                + " No resubmission happens without the operator.")
        return self._message(text)


FIXES = {
    "SSN_MISMATCH": "Confirm the SSN against the Social Security card and correct line 1.",
    "DOB_MISMATCH": "Correct the date of birth to match SSA records.",
    "DUPLICATE_FILING": "Check whether a return was already accepted; file by paper if identity theft is suspected.",
    "MISSING_SCHEDULE": "Attach the missing schedule and resubmit.",
    "AGI_MISMATCH": "Use the prior year AGI from the accepted prior year return.",
}


def make_client(scenario: dict) -> anthropic.Anthropic:
    transport = httpx2.MockTransport(StubHandler(scenario))
    return anthropic.Anthropic(
        api_key="stub-no-real-key",
        base_url="http://stub.local",
        http_client=httpx2.Client(transport=transport),
        max_retries=2,
    )
