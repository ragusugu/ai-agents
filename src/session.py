"""Session persistence, conversation history trimming (sliding window), and token accounting."""

import json
import os
import re
import time
import tempfile
from pathlib import Path

from model import DeskError
from telemetry import sent_tokens as _sent_tokens

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.path.join(ROOT_DIR, "save")
SESSIONS_DIR = SAVE_DIR  # Backwards compatibility alias


def _session_path(name):
    """Refuse traversal and linked session locations."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name or ""):
        raise DeskError("Session name may only use letters, digits, '_' and '-'.")
    folder = Path(SAVE_DIR)
    path = folder / f"{name}.json"
    if any(p.is_symlink() or p.is_junction() for p in (folder, path)):
        raise DeskError("Session paths cannot be links.")
    return str(path)


def _validate_session(data):
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise DeskError("Session must contain a message list.")
    for key in ("total_in", "total_out"):
        if type(data.get(key, 0)) is not int or data.get(key, 0) < 0:
            raise DeskError("Session token totals must be nonnegative integers.")
    if "model" in data and (not isinstance(data["model"], str) or not data["model"].strip()):
        raise DeskError("Session model must be a nonempty string.")
    messages = data["messages"]
    if len(messages) % 2:
        raise DeskError("Session must contain only complete successful turns.")
    for i, message in enumerate(messages):
        if not isinstance(message, dict) or message.get("role") != ("user" if i % 2 == 0 else "assistant"):
            raise DeskError("Session roles must alternate user and assistant.")
        blocks = message.get("content")
        if not isinstance(blocks, list) or not blocks:
            raise DeskError("Session messages need text content.")
        if any(not isinstance(b, dict) or set(b) != {"text"} or not isinstance(b["text"], str) or not b["text"].strip() for b in blocks):
            raise DeskError("Session contains invalid text content.")
    return data


def save_session(name, state):
    """Publish a complete saved session atomically; failed writes preserve the old one."""
    path = _session_path(name)
    data = {"model": state["model"], "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_in": state["total_in"], "total_out": state["total_out"], "messages": state["messages"]}
    _validate_session(data)
    temporary = None
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=SAVE_DIR, prefix="."+name+"-", suffix=".tmp", delete=False) as f:
            temporary = f.name
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    except (OSError, ValueError, TypeError) as exc:
        raise DeskError("Could not save session; previous saved session preserved.") from exc
    finally:
        if temporary is not None and os.path.exists(temporary):
            try: os.unlink(temporary)
            except OSError: pass
    return path


def load_session(name):
    """Validate the entire saved state before it can replace live history."""
    path = _session_path(name)
    if not os.path.exists(path):
        legacy = Path(ROOT_DIR) / "sessions" / f"{name}.json"
        if not legacy.exists():
            raise DeskError(f"No saved session named '{name}'.")
        if any(p.is_symlink() or p.is_junction() for p in (legacy.parent, legacy)):
            raise DeskError("Session paths cannot be links.")
        path = str(legacy)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeError, ValueError) as exc:
        raise DeskError("Could not read valid saved session JSON.") from exc
    return _validate_session(data)


def _estimate_tokens(messages):
    """Rough token count of the history: about 4 characters per token for English."""
    chars = sum(len(block.get("text", "")) for m in messages for block in m["content"])
    return chars // 4 + 1


def trim_history(messages, limit):
    """Sliding window: drop the oldest user/assistant pairs until history fits `limit`.

    messages looks like [u0, a0, u1, a1, ..., u_new]. The first pair (u0, a0) is pinned
    (stretch goal), so trimming starts at index 2. Pairs are dropped together because
    Bedrock requires user/assistant turns to alternate. The system prompt is sent
    separately on every call, so it is always kept. Returns the number of pairs dropped.
    """
    dropped = 0
    while _estimate_tokens(messages) > limit and len(messages) > 3:
        del messages[2:4]
        dropped += 1
    return dropped
