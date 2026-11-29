
import threading
import io
from contextlib import redirect_stdout
from pathlib import Path

from flask import Flask, jsonify, render_template

from agent.autonomous_controller import run_autofix


PROJECT_ROOT = Path(__file__).resolve().parent.parent

app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / "templates"),
    static_folder=str(PROJECT_ROOT / "static")
)

state = {
    "status": "idle",
    "message": "AutoFix AI is ready.",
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
        return len(message)


def run_agent():
    logger = DashboardLogger()

    with state_lock:
        state["status"] = "running"
        state["message"] = "Autonomous repair started."
        state["logs"] = []
        state["result"] = None

    try:
        with redirect_stdout(logger):
            result = run_autofix(
                str(PROJECT_ROOT / "demo_project")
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

    with state_lock:
        if state["status"] == "running":
            return jsonify({
                "message": "A repair process is already running."
            }), 409

        worker = threading.Thread(
            target=run_agent,
            daemon=True
        )
        worker.start()

    return jsonify({
        "message": "AutoFix AI started successfully."
    })


@app.route("/status")
def get_status():
    with state_lock:
        return jsonify({
            "status": state["status"],
            "message": state["message"],
            "logs": list(state["logs"]),
            "result": state["result"]
        })


if __name__ == "__main__":
    print("Starting AutoFix AI Dashboard...")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
