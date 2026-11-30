
import threading
import subprocess
import os
import io
from contextlib import redirect_stdout
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from agent.autonomous_controller import run_autofix
from agent.safety_manager import (
    approve_repair,
    reject_repair,
    get_approval_status,
    activate_kill_switch,
    deactivate_kill_switch,
    is_kill_switch_active,
    get_repair_history,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / "templates"),
    static_folder=str(PROJECT_ROOT / "static")
)

state = {
    "status": "idle",
    "message": "AutoFix AI is ready.",
    "mode": "unattended",
    "logs": [],
    "result": None
}

state_lock = threading.Lock()
worker = None


class DashboardLogger(io.StringIO):
    def write(self, message):
        if message.strip():
            with state_lock:
                state["logs"].append(message.strip())
                state["logs"] = state["logs"][-500:]
        return len(message)


def run_agent(unattended=True):
    logger = DashboardLogger()

    with state_lock:
        state["status"] = "running"
        state["mode"] = "unattended" if unattended else "manual"
        state["message"] = "AutoFix AI execution started."
        state["logs"] = []
        state["result"] = None

    try:
        with redirect_stdout(logger):
            result = run_autofix(
                str(PROJECT_ROOT / "demo_project"),
                max_attempts=3,
                unattended=unattended
            )

        with state_lock:
            state["result"] = result
            state["status"] = result.get("status", "completed")
            state["message"] = result.get(
                "message", "Execution completed."
            )

    except Exception as error:
        with state_lock:
            state["status"] = "error"
            state["message"] = str(error)

    finally:
        logger.close()


@app.route("/")
def dashboard():
    return render_template("index.html")


@app.route("/start", methods=["POST"])
def start_repair():
    global worker

    if is_kill_switch_active():
        return jsonify({
            "status": "blocked",
            "message": "Emergency Kill Switch is active."
        }), 423

    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "unattended")

    if mode not in ("unattended", "manual"):
        return jsonify({
            "status": "error",
            "message": "Mode must be unattended or manual."
        }), 400

    unattended = mode == "unattended"

    with state_lock:
        if worker is not None and worker.is_alive():
            return jsonify({
                "status": "running",
                "message": "A repair process is already running."
            }), 409

        worker = threading.Thread(
            target=run_agent,
            args=(unattended,),
            daemon=True
        )
        worker.start()

    return jsonify({
        "status": "started",
        "mode": mode,
        "message": (
            "Low-risk unattended repair started."
            if unattended
            else "Manual approval repair started."
        )
    })


@app.route("/status", methods=["GET"])
def get_status():
    with state_lock:
        return jsonify({
            "status": state["status"],
            "message": state["message"],
            "mode": state["mode"],
            "logs": list(state["logs"]),
            "result": state["result"]
        })


@app.route("/approval", methods=["GET"])
def approval_status():
    return jsonify(get_approval_status())


@app.route("/approve", methods=["POST"])
def approve():
    result = approve_repair()
    status_code = 200 if result["status"] == "approved" else 400
    return jsonify(result), status_code


@app.route("/reject", methods=["POST"])
def reject():
    result = reject_repair()
    status_code = 200 if result["status"] == "rejected" else 400
    return jsonify(result), status_code


@app.route("/kill-switch", methods=["GET"])
def kill_switch_status():
    return jsonify({"active": is_kill_switch_active()})


@app.route("/kill-switch/activate", methods=["POST"])
def kill_switch_activate():
    return jsonify(activate_kill_switch())


@app.route("/kill-switch/deactivate", methods=["POST"])
def kill_switch_deactivate():
    return jsonify(deactivate_kill_switch())


@app.route("/history", methods=["GET"])
def repair_history():
    return jsonify({"history": get_repair_history()})


@app.route("/health", methods=["GET"])
def health():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass

    gemini_configured = bool(os.getenv("GEMINI_API_KEY"))

    docker_status = "disconnected"
    docker_image = False
    docker_detail = ""
    try:
        info = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True, text=True, timeout=10
        )
        if info.returncode == 0 and info.stdout.strip():
            docker_status = "connected"
            docker_detail = "Docker " + info.stdout.strip()
            img = subprocess.run(
                ["docker", "image", "inspect", "autofix-ai-runner:latest"],
                capture_output=True, text=True, timeout=10
            )
            docker_image = img.returncode == 0
        else:
            docker_detail = "Docker daemon not reachable"
    except FileNotFoundError:
        docker_detail = "Docker CLI not installed"
    except subprocess.TimeoutExpired:
        docker_detail = "Docker check timed out"
    except Exception as exc:
        docker_detail = "Docker check failed: " + str(exc)

    return jsonify({
        "gemini": {"api_key_configured": gemini_configured},
        "docker": {
            "status": docker_status,
            "image_available": docker_image,
            "detail": docker_detail,
        },
        "safety_controller": {"loaded": True},
        "kill_switch": {"active": is_kill_switch_active()},
    })


if __name__ == "__main__":
    print("Starting AutoFix AI Dashboard...")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
