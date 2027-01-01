"""Single-use, owner initiated jobs. Never register these as callable model tools."""
import json
import re
import threading
from typing import TypedDict

from core import security_hub as policy

ACTIONS = ("Hermes", "OpenClaw", "Read Letta", "Replace Letta")
_slots = threading.BoundedSemaphore(1)


class Job(TypedDict, total=False):
    action: str
    text: str
    result: str
    checked: bool


def check_access():
    if policy.tool_execution_blocked() or not policy.is_permitted("external_comms_enabled"):
        raise PermissionError("External communication is disabled")
    if not policy.verify_brain_integrity().get("ok"):
        raise PermissionError("Integrity check failed")


def request_job(action, text, cfg, cancel):
    import httpx
    name = action.lower() if action in ACTIONS[:2] else "letta"
    token = cfg.get(name + "_token", "")
    if not token or not token.isascii() or not token.isprintable():
        raise ValueError("Missing token")
    if name == "letta":
        ident = cfg.get("letta_agent_id", "")
        if not re.fullmatch(r"agent-[a-zA-Z0-9_-]{1,100}", ident):
            raise ValueError("Invalid Letta agent ID")
        url = "http://127.0.0.1:8283/v1/agents/" + ident + "/core-memory/blocks/ayat"
        method = "GET" if action == "Read Letta" else "PATCH"
        payload = None if method == "GET" else {"value": text}
    else:
        port, model = (8642, "hermes-agent") if name == "hermes" else (18789, "openclaw:ayat")
        url = f"http://127.0.0.1:{port}/v1/chat/completions"
        method = "POST"
        payload = {"model": model, "stream": False, "messages": [{"role": "user", "content": text}]}

    with httpx.Client(trust_env=False, follow_redirects=False, timeout=45) as client:
        check_access()
        if cancel.is_set():
            raise InterruptedError
        with client.stream(method, url, json=payload, headers={"Authorization": "Bearer " + token}) as res:
            res.raise_for_status()
            data = bytearray()
            for chunk in res.iter_bytes():
                if cancel.is_set() or policy.tool_execution_blocked():
                    raise InterruptedError
                if len(data) + len(chunk) > 262144:
                    raise ValueError("Oversized reply")
                data.extend(chunk)
    reply = json.loads(data)
    if name == "letta":
        answer = reply["value"]
        if reply["label"] != "ayat" or (method == "PATCH" and answer != text):
            raise ValueError("Unconfirmed memory operation")
    else:
        answer = reply["choices"][0]["message"]["content"]
    if not isinstance(answer, str) or (name != "letta" and not answer.strip()):
        raise ValueError("No response")
    return policy.wrap_untrusted(name, answer[:12000])


def run_job(action, text, cancel, *, approved=False):
    """Approval belongs to this exact operation. Do not replay ambiguous failures."""
    if approved is not True or action not in ACTIONS:
        raise PermissionError
    if len(text) > 4000 or (action != "Read Letta" and not text.strip()):
        raise ValueError("Enter 1–4000 characters")
    from langgraph.graph import StateGraph, START, END
    from langgraph.checkpoint.memory import InMemorySaver
    from memory.config_manager import load_api_keys

    def validate(state):
        check_access()
        if cancel.is_set():
            raise InterruptedError
        return {"checked": True}

    def execute(state):
        if not state.get("checked"):
            raise PermissionError
        return {"result": request_job(state["action"], state["text"], load_api_keys(), cancel)}

    def finish(state):
        check_access()
        if cancel.is_set():
            raise InterruptedError
        return {"result": state["result"]}

    if not _slots.acquire(blocking=False):
        raise RuntimeError("Job already running")
    try:
        policy.audit_event("extension_request", {"action": action})
        graph = StateGraph(Job)
        graph.add_node("validate", validate)
        graph.add_node("execute", execute)
        graph.add_node("finish", finish)
        for a, b in [(START, "validate"), ("validate", "execute"), ("execute", "finish"), ("finish", END)]:
            graph.add_edge(a, b)
        app = graph.compile(checkpointer=InMemorySaver())
        result = app.invoke({"action": action, "text": text}, {"configurable": {"thread_id": "single"}})
        policy.audit_event("extension_reply", {"action": action})
        return result["result"]
    except Exception:
        policy.audit_event("extension_unconfirmed", {"action": action}, status="error")
        raise
    finally:
        _slots.release()
