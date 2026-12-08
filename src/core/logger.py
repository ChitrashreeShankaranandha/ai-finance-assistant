"""
Centralized logging utility for AI Finance Assistant.
Logs to console and persists to Hugging Face Dataset as session-based JSON.
"""

import atexit
import os
import json
import threading
import uuid
from datetime import datetime

HF_DATASET_REPO = "ChitrashreeShankaranandha/ai-finance-assistant-logs"


def _get_session_id() -> str:
    """Get or create session ID from environment."""
    session_id = os.getenv("CURRENT_SESSION_ID")
    if not session_id:
        timestamp  = datetime.now().strftime("%H%M%S")
        unique_id  = str(uuid.uuid4())[:8]
        session_id = f"session_{timestamp}_{unique_id}"
        os.environ["CURRENT_SESSION_ID"] = session_id
    return session_id


def _new_session(session_id: str) -> dict:
    """Create a new session object."""
    return {
        "session_id":    session_id,
        "session_start": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "session_end":   None,
        "total_actions": 0,
        "events":        []
    }


def _get_session_data(session_id: str) -> dict:
    """Get existing session data from HF or create new."""
    HF_TOKEN = os.getenv("HF_TOKEN")
    if not HF_TOKEN:
        return _new_session(session_id)

    try:
        from huggingface_hub import HfApi
        api      = HfApi(token=HF_TOKEN)
        date_str = datetime.now().strftime("%Y-%m-%d")
        filename = f"sessions/{date_str}/{session_id}.json"

        existing_path = api.hf_hub_download(
            repo_id=HF_DATASET_REPO,
            filename=filename,
            repo_type="dataset",
            token=HF_TOKEN
        )
        with open(existing_path, "r") as f:
            return json.load(f)
    except Exception:
        return _new_session(session_id)


# ── Background uploader ───────────────────────────────────────
# Evals showed the old design (download + re-upload the session file inside
# every log call) added ~2.7s to each request. Sessions now live in memory;
# log() only marks a session dirty, and one daemon thread uploads the latest
# snapshot. Bursts of log calls collapse into a single upload.

_sessions: dict[str, dict] = {}
_dirty: set[str] = set()
_lock = threading.Lock()
_wake = threading.Event()
_worker: threading.Thread | None = None


def _upload_loop():
    while True:
        _wake.wait()
        _wake.clear()
        _flush_dirty()


def _flush_dirty():
    with _lock:
        pending = [(sid, json.loads(json.dumps(_sessions[sid], default=str))) for sid in _dirty]
        _dirty.clear()
    for _, snapshot in pending:
        _save_session_to_hf(snapshot)


def _schedule_upload(session_id: str):
    global _worker
    if not os.getenv("HF_TOKEN"):
        return
    with _lock:
        _dirty.add(session_id)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_upload_loop, name="hf-log-uploader", daemon=True)
            _worker.start()
    _wake.set()


def flush_logs():
    """Upload any pending session data now (called at interpreter exit)."""
    if os.getenv("HF_TOKEN"):
        _flush_dirty()


atexit.register(flush_logs)


def _save_session_to_hf(session_data: dict):
    """Save/update session JSON to HF Dataset."""
    HF_TOKEN = os.getenv("HF_TOKEN")
    if not HF_TOKEN:
        return

    try:
        from huggingface_hub import HfApi
        api        = HfApi(token=HF_TOKEN)
        date_str   = datetime.now().strftime("%Y-%m-%d")
        session_id = session_data["session_id"]
        filename   = f"sessions/{date_str}/{session_id}.json"

        content = json.dumps(session_data, indent=2)
        api.upload_file(
            path_or_fileobj=content.encode(),
            path_in_repo=filename,
            repo_id=HF_DATASET_REPO,
            repo_type="dataset",
            token=HF_TOKEN
        )
    except Exception as e:
        print(f"[WARNING] Could not save session to HF Dataset: {str(e)}")


def log(level: str, category: str, message: str, **kwargs):
    """
    Centralized logger for the AI Finance Assistant.
    Buffers events per session in memory; uploads to the HF Dataset in the
    background so logging never blocks a user request.
    """
    timestamp  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    session_id = _get_session_id()

    # Build extra fields string for console
    extras     = " | ".join([f"{k}={v}" for k, v in kwargs.items()])
    extras_str = f" | {extras}" if extras else ""

    # Always print to console
    print(f"[{timestamp}] [{level}] [{category}] {message}{extras_str}")

    # Build event entry
    event = {
        "timestamp": timestamp,
        "level":     level,
        "category":  category,
        "message":   message,
        **kwargs
    }

    with _lock:
        session_data = _sessions.get(session_id)
    if session_data is None:
        # First event of this session in this process: resume from HF if it
        # exists (e.g. after a Space restart), once, not on every call.
        loaded = _get_session_data(session_id) if os.getenv("HF_TOKEN") else _new_session(session_id)
        with _lock:
            session_data = _sessions.setdefault(session_id, loaded)

    with _lock:
        session_data["events"].append(event)
        session_data["total_actions"] = len(session_data["events"])
        session_data["session_end"]   = timestamp

    _schedule_upload(session_id)


# ── Convenience functions ─────────────────────────────────────
def log_info(category: str, message: str, **kwargs):
    log("INFO", category, message, **kwargs)

def log_usage(category: str, message: str, **kwargs):
    log("USAGE", category, message, **kwargs)

def log_security(category: str, message: str, **kwargs):
    log("SECURITY", category, message, **kwargs)

def log_trade(category: str, message: str, **kwargs):
    log("TRADE", category, message, **kwargs)

def log_error(category: str, message: str, **kwargs):
    log("ERROR", category, message, **kwargs)