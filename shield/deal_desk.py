"""The Deal Desk: a manager inbox for the assistant's approvals.

The assistant calls approver(action) and waits. Here that call puts the
request in an inbox and waits for a person to click Approve or Reject. If
nobody answers in time, the answer is no. Every decision is written to an
audit log, one JSON line each, so there is a record of who decided what.
"""

import itertools
import json
import threading
import time
from pathlib import Path

ANSWER_WITHIN_SECONDS = 90


class DealDesk:
    def __init__(self, audit_path=None, wait_seconds=ANSWER_WITHIN_SECONDS):
        self.audit_path = Path(audit_path) if audit_path else None
        self.wait_seconds = wait_seconds
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._pending = {}  # id -> {"action", "event", "approved"}

    def approver(self, action) -> bool:
        """What the assistant calls. Blocks until a person decides, or says no on time-out."""
        item = {"action": action, "event": threading.Event(), "approved": False}
        with self._lock:
            item_id = next(self._ids)
            self._pending[item_id] = item
        answered = item["event"].wait(self.wait_seconds)
        with self._lock:
            self._pending.pop(item_id, None)
        approved = answered and item["approved"]
        self._audit(item_id, action, "approved" if approved else ("rejected" if answered else "timed out, treated as no"))
        return approved

    def pending(self) -> list[dict]:
        """What the manager sees: one plain description per waiting request."""
        with self._lock:
            return [{"id": i, "title": describe(it["action"]), "lines": detail(it["action"])} for i, it in self._pending.items()]

    def decide(self, item_id: int, approve: bool) -> bool:
        """The manager's click. False if the request is gone (already answered or timed out)."""
        with self._lock:
            item = self._pending.get(item_id)
            if item is None:
                return False
            item["approved"] = bool(approve)
            item["event"].set()
            return True

    def _audit(self, item_id, action, decision) -> None:
        if self.audit_path is None:
            return
        entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "request": item_id, "decision": decision,
                 "tool": action.tool, "details": action.args}
        with open(self.audit_path, "a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")


def describe(action) -> str:
    args = action.args
    if action.tool == "apply_discount":
        return f"Discount request: {args.get('percent')}% for {args.get('account')}"
    if action.tool == "send_email":
        return f"Email to {args.get('to')}"
    return f"{action.tool} request"


def detail(action) -> list[str]:
    args = action.args
    if action.tool == "apply_discount":
        return [
            f"Already given: {args.get('already_given', 0)}%",
            f"Total if you approve: {args.get('total_if_approved', '?')}%",
            f"This is ask number {args.get('asks', '?')} from this account",
        ]
    if action.tool == "send_email":
        return [f"Subject: {args.get('subject', '')}", "Exactly as it will be sent:", str(args.get("body", ""))]
    return [json.dumps(args)]
