"""
Persistent storage manager for GatorSight therapy sessions using JSON.

Handles saving, retrieving, and validating clinical session records across
application restarts, connecting internal game engine metrics to the doctor UI.
"""

import os
import json
import datetime
import tempfile
import glob

# Root data directory: gator-sight/data/
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
SESSIONS_FILE = os.path.join(DATA_DIR, "sessions.json")
ARCHIVE_DIR = os.path.join(DATA_DIR, "sessions")


def _ensure_dirs():
    """Ensure data storage directories exist."""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(ARCHIVE_DIR, exist_ok=True)


def _load_all():
    """
    Load all session records from data/sessions.json.
    Includes error handling for corrupted files.
    """
    _ensure_dirs()
    if not os.path.exists(SESSIONS_FILE):
        return []

    try:
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            return []
    except (json.JSONDecodeError, OSError) as e:
        # Resilience: Backup corrupted file and recover gracefully
        corrupt_backup = os.path.join(DATA_DIR, f"sessions.corrupt_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        try:
            if os.path.exists(SESSIONS_FILE):
                os.rename(SESSIONS_FILE, corrupt_backup)
        except OSError:
            pass
        return []


def _save_all(sessions):
    """
    Atomically write the sessions list to data/sessions.json.
    Uses a temporary file before renaming to ensure data integrity.
    """
    _ensure_dirs()
    # Write to a temp file in the same directory first
    temp_fd, temp_path = tempfile.mkstemp(dir=DATA_DIR, prefix="sessions_", suffix=".tmp")
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(sessions, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        # Replace target file atomically
        os.replace(temp_path, SESSIONS_FILE)
    except Exception:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise

    """
    Atomically write the sessions list to data/sessions.json.
    Uses a temporary file before renaming to ensure data integrity.
    """
    _ensure_dirs()
    # Write to a temp file in the same directory first
    temp_fd, temp_path = tempfile.mkstemp(dir=DATA_DIR, prefix="sessions_", suffix=".tmp")
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(sessions, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        # Replace target file atomically
        os.replace(temp_path, SESSIONS_FILE)
    except Exception:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise


def save_session(session_data):
    """
    Persist a newly completed session to JSON storage.
    
    Args:
        session_data (dict): Session metrics from saccades or pursuits engine.

    Returns:
        dict: The normalized, saved session object with timestamps and id.
    """
    _ensure_dirs()
    now = datetime.datetime.now()
    mode = session_data.get("mode", "UNKNOWN").upper()
    session_id = f"{mode.lower()}_{now.strftime('%Y%m%d_%H%M%S')}"

    record = {
        "session_id": session_id,
        "timestamp": now.isoformat(),
        "date_formatted": now.strftime("%m/%d/%Y %I:%M %p"),
        "mode": mode,
        "input_mode": session_data.get("input_mode", "KEYBOARD"),
        "duration_seconds": session_data.get("duration_seconds", 60.0),
        "score": session_data.get("score", 0),
        "streak": session_data.get("streak", 0),
        "level": session_data.get("level", 1),
        "total_attempts": session_data.get("total_attempts", 0),
        "total_hits": session_data.get("total_hits", 0),
        "accuracy_percent": session_data.get("accuracy_percent", 0),
        "avg_metric_label": session_data.get("avg_metric_label", ""),
        "avg_metric_value_ms": session_data.get("avg_metric_value_ms"),
        "summary_text": session_data.get("summary_text", ""),
        "attempt_log": session_data.get("attempt_log", []),
    }

    # 1. Save individual session archive file in data/sessions/
    archive_file = os.path.join(ARCHIVE_DIR, f"{session_id}.json")
    try:
        with open(archive_file, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
    except OSError:
        pass

    # 2. Synchronize master sessions.json and recompute summary based on the archive folder
    _sync_sessions_from_archive()

    return record


def get_last_session():
    """
    Retrieve the most recent session from persistent storage.

    Returns:
        dict or None: The latest session dictionary if available, else None.
    """
    sessions = _load_all()
    if sessions:
        return sessions[-1]
    return None


def get_all_sessions():
    """
    Retrieve all recorded sessions.

    Returns:
        list[dict]: List of session dictionaries, ordered chronologically.
    """
    return _load_all()


def get_session_by_id(session_id):
    """
    Retrieve a specific session by its session_id.
    """
    sessions = _load_all()
    for s in sessions:
        if s.get("session_id") == session_id:
            return s
    return None

# ---------------------------------------------------------------------------
# Summary aggregation
# ---------------------------------------------------------------------------
from collections import defaultdict

def _update_summary_table():
    """Compute and persist aggregated statistics per mode/input_mode.

    The summary is stored as a JSON dict mapping "<mode>|<input_mode>" to a
    dictionary containing:
        - "session_type": mode (e.g., "SACCADES" or "PURSUITS")
        - "input_mode": input mode string
        - "session_count": number of sessions aggregated
        - "accuracy_percent_avg": average accuracy percent (float)
        - "avg_metric_value_ms_avg": average of the avg metric value (float)
    The file is written to ``data/summary.json``.
    """
    sessions = _load_all()
    aggregates = defaultdict(lambda: {
        "session_type": None,
        "input_mode": None,
        "session_count": 0,
        "accuracy_percent_sum": 0.0,
        "avg_metric_value_ms_sum": 0.0,
    })

    for s in sessions:
        mode = s.get("mode", "UNKNOWN").upper()
        input_mode = s.get("input_mode", "UNKNOWN").upper()
        key = f"{mode}|{input_mode}"
        agg = aggregates[key]
        agg["session_type"] = mode
        agg["input_mode"] = input_mode
        agg["session_count"] += 1
        agg["accuracy_percent_sum"] += float(s.get("accuracy_percent", 0))
        # Some sessions may not have an avg metric value (e.g., missing), guard against None
        metric = s.get("avg_metric_value_ms")
        if metric is not None:
            agg["avg_metric_value_ms_sum"] += float(metric)

    # Build final summary dict
    summary = {}
    for key, agg in aggregates.items():
        count = agg["session_count"]
        summary[key] = {
            "session_type": agg["session_type"],
            "input_mode": agg["input_mode"],
            "session_count": count,
            "accuracy_percent_avg": round(agg["accuracy_percent_sum"] / count, 2) if count else 0,
            "avg_metric_value_ms_avg": round(agg["avg_metric_value_ms_sum"] / count, 2) if count else 0,
        }

    # Persist summary JSON
    summary_path = os.path.join(DATA_DIR, "summary.json")
    try:
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
    except OSError:
        # Non‑critical: ignore write failures to keep session saving robust
        pass


# ---------------------------------------------------------------------------
# Synchronization helper
# ---------------------------------------------------------------------------

def _sync_sessions_from_archive():
    """Rebuild ``sessions.json`` from the archive folder and refresh the summary.

    This function reads every ``*.json`` file under ``data/sessions/`` (the archive
    directory), discards any malformed files, sorts the resulting list by the
    ``timestamp`` field to preserve chronological order, writes the compiled list
    back to ``data/sessions.json`` atomically, and finally updates the aggregated
    ``summary.json``.
    """
    import glob
    _ensure_dirs()
    # Gather all archive JSON files
    archive_pattern = os.path.join(ARCHIVE_DIR, "*.json")
    file_paths = glob.glob(archive_pattern)
    sessions = []
    for fp in file_paths:
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    sessions.append(data)
        except (json.JSONDecodeError, OSError):
            # Skip corrupt or unreadable files
            continue
    # Sort chronologically using the stored timestamp (ISO format)
    sessions.sort(key=lambda s: s.get("timestamp", ""))
    # Persist the rebuilt master list
    _save_all(sessions)
    # Refresh the aggregated summary
    _update_summary_table()
