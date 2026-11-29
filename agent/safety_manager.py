
import json
import threading
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / "logs"

APPROVAL_FILE = LOG_DIR / "approval_state.json"
HISTORY_FILE = LOG_DIR / "repair_history.jsonl"
KILL_SWITCH_FILE = LOG_DIR / "KILL_SWITCH"

_lock = threading.RLock()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _ensure_logs():
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def _read_approval():
    _ensure_logs()

    if not APPROVAL_FILE.exists():
        return {"status": "idle", "request": None}

    try:
        return json.loads(APPROVAL_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"status": "idle", "request": None}


def _write_approval(data):
    _ensure_logs()
    temporary = APPROVAL_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )
    temporary.replace(APPROVAL_FILE)


def request_approval(file, risk_score, risk_level, patch_preview):
    with _lock:
        if is_kill_switch_active():
            return {
                "status": "blocked",
                "message": "Emergency Kill Switch is active."
            }

        request = {
            "request_id": datetime.now().strftime("%Y%m%d%H%M%S%f"),
            "file": str(file),
            "risk_score": risk_score,
            "risk_level": str(risk_level),
            "patch_preview": str(patch_preview),
            "created_at": _now()
        }

        _write_approval({
            "status": "pending",
            "request": request
        })

        record_history(
            "approval_requested",
            {
                "file": str(file),
                "risk_score": risk_score,
                "risk_level": str(risk_level)
            }
        )

        return {
            "status": "pending",
            "request": request,
            "message": "Human approval is required before applying this repair."
        }


def get_approval_status():
    with _lock:
        return _read_approval()


def approve_repair():
    with _lock:
        if is_kill_switch_active():
            return {
                "status": "blocked",
                "message": "Cannot approve while Kill Switch is active."
            }

        data = _read_approval()

        if data.get("status") != "pending":
            return {
                "status": "error",
                "message": "There is no pending repair request."
            }

        data["status"] = "approved"
        data["approved_at"] = _now()
        _write_approval(data)

        record_history("repair_approved", data.get("request", {}))

        return {
            "status": "approved",
            "message": "Repair approved by the user."
        }


def reject_repair():
    with _lock:
        data = _read_approval()

        if data.get("status") != "pending":
            return {
                "status": "error",
                "message": "There is no pending repair request."
            }

        data["status"] = "rejected"
        data["rejected_at"] = _now()
        _write_approval(data)

        record_history("repair_rejected", data.get("request", {}))

        return {
            "status": "rejected",
            "message": "Repair rejected. No approval was granted."
        }


def consume_approval():
    with _lock:
        if is_kill_switch_active():
            return False

        data = _read_approval()

        if data.get("status") != "approved":
            return False

        data["status"] = "consumed"
        data["consumed_at"] = _now()
        _write_approval(data)

        return True


def activate_kill_switch(reason="Emergency stop requested"):
    with _lock:
        _ensure_logs()
        KILL_SWITCH_FILE.write_text(
            json.dumps({
                "active": True,
                "reason": str(reason),
                "activated_at": _now()
            }, indent=4),
            encoding="utf-8"
        )

        record_history("kill_switch_activated", {"reason": str(reason)})

        return {
            "status": "active",
            "message": "Emergency Kill Switch activated."
        }


def deactivate_kill_switch():
    with _lock:
        _ensure_logs()

        if KILL_SWITCH_FILE.exists():
            KILL_SWITCH_FILE.unlink()

        record_history("kill_switch_deactivated", {})

        return {
            "status": "inactive",
            "message": "Emergency Kill Switch deactivated."
        }


def is_kill_switch_active():
    return KILL_SWITCH_FILE.exists()


def record_history(event, details=None):
    with _lock:
        _ensure_logs()

        entry = {
            "timestamp": _now(),
            "event": str(event),
            "details": details or {}
        }

        with HISTORY_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")

        return entry


def get_repair_history(limit=50):
    _ensure_logs()

    if not HISTORY_FILE.exists():
        return []

    try:
        limit = max(1, min(int(limit), 500))

        lines = HISTORY_FILE.read_text(
            encoding="utf-8"
        ).splitlines()

        history = []

        for line in lines[-limit:]:
            try:
                history.append(json.loads(line))
            except json.JSONDecodeError:
                continue

        return list(reversed(history))

    except (OSError, ValueError):
        return []


if __name__ == "__main__":
    print("AutoFix AI Safety Manager")
    print("Kill switch active:", is_kill_switch_active())
    print("Approval status:", get_approval_status()["status"])
    print("History entries:", len(get_repair_history()))
