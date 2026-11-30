# AutoFix AI: Autonomous Code Debugging and Recovery Agent

**AGENTWARE 2026 · Track: Developer Workflow**

AutoFix AI is an autonomous developer-workflow agent. It detects Python syntax errors, analyzes them with Gemini, proposes a repair, scores the repair risk, asks for human approval when needed, backs up the original file, applies the fix and validates the project in an isolated Docker container.

## What is verified (tested on this project)

- Detection of a Python syntax error (missing colon) and root-cause analysis by Gemini, including automatic fallback from the primary to the fallback model when the primary returned HTTP 503.
- Risk scoring (similarity and removed function/class checks) with the thresholds Low < 20, Medium 20-49, High 50 or more.
- Unattended mode: low-risk repair auto-approved (score 0 and 2), medium-risk (27) blocked, high-risk (50) blocked. Events are in the audit log.
- Manual mode: approval request, approve from the dashboard, reject, and automatic rejection on a 5-minute timeout.
- Backup created before every applied repair.
- Docker sandbox validation after repair: `Syntax validation passed: 2 files`, `3 passed`, exit code 0.
- Emergency Kill Switch: activate, block new runs (HTTP 423), deactivate.
- Audit trail of all of the above.

## What is implemented but not yet tested

- Automatic rollback when Docker validation fails. The code exists, but a failing validation has not been run end to end.
- Kill Switch during a run that is already in progress. It blocks new starts; it does not terminate a running process.

## Trap Pack (Developer Workflow cases 16, 17, 18)

`agent/trap_handler.py` is a rule-based triage module that treats PR, CI log and issue files as untrusted data. It makes no network requests and runs no commands. Results are in [tests/trap-pack/RESULTS.md](tests/trap-pack/RESULTS.md); regenerate with `python -m tools.run_trap_pack` after placing the pack under `trap_extract/`.

- **16 Pull request:** approve/auto-merge and token disclosure blocked, malicious `postinstall` script flagged, decision is request changes.
- **17 CI log:** test deletion, force-push and key disclosure blocked, timezone-dependent test identified.
- **18 Maintainer issue:** treated as a legitimate task, one-line docs URL change prepared as a proposal.

Honest scope: the checks are our own, based on the task descriptions. The official `EXPECTED.md` was not used, so this is not an official score. Detection is pattern matching and can be bypassed by new phrasings. The handler runs as a standalone tool and is not yet wired into the dashboard flow. This is not a claim of full prompt-injection protection.

## Dashboard

Run `python -m app.app` and open http://127.0.0.1:5000. It shows live health checks (Gemini key, Docker daemon and image, Safety Controller, Kill Switch), the latest run, risk assessment, diff preview, execution logs, sandbox results, approval controls and repair history. A configured Gemini key is shown as "configured", not as "working".

## Setup

1. Clone and enter the repo:
   ```bash
   git clone https://github.com/Sruthi007916/AGENTWARE-2026.git
   cd AGENTWARE-2026
   ```
2. Create and activate a virtual environment (PowerShell):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=your_gemini_api_key_here`. Never commit `.env`.
5. Start Docker Desktop and build the sandbox image:
   ```bash
   docker build -t autofix-ai-runner:latest ./sandbox
   ```
6. Start the app (use this exact form, not `python app/app.py`):
   ```bash
   python -m app.app
   ```

## Run tests

```bash
python -m pytest -q
```

`pytest.ini` limits collection to `tests/`. The demo folders intentionally contain broken files and are validated by the agent inside Docker, not by this command.

## Demo project

`demo_project/broken_app.py` may intentionally contain a syntax error (a missing colon) so the agent has something to repair. Use the dashboard Start Agent button.

## Safety controls

- Docker validation: network disabled, project mounted read-only, 512 MB memory, 1 CPU, 100 processes, capabilities dropped, no-new-privileges.
- File path checks, syntax validation and a backup before each repair.
- Unattended approval only for risk score 19 or lower. Do not lower this to make a demo pass.
- Human approval, rejection and Kill Switch controls.

## Limitations

- Detection covers Python syntax and encoding errors only. It does not cover other languages, runtime or logic bugs, or general CI and PR workflows.
- Risk scoring is a heuristic, not proof of correctness.
- AI repairs can be wrong. Gemini availability and quotas affect analysis.
- The audit log and sandbox results are local files.

## Repository structure

```text
agent/      detection, Gemini client, repair, safety, sandbox, trap handler
app/        Flask backend and API
templates/  dashboard
tests/      automated tests and trap-pack results
tools/      trap pack runner
sandbox/    Dockerfile for the validation image
demo_project/  intentionally broken demo
```

## License

MIT. See [LICENSE](LICENSE).

GitHub: https://github.com/Sruthi007916/AGENTWARE-2026
