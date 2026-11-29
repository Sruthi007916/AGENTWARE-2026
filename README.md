\# AutoFix AI — Autonomous Code Debugging and Recovery Agent



AutoFix AI is an autonomous developer-workflow agent that detects Python syntax errors, analyzes the issue using Gemini, proposes a repair, evaluates repair risk, creates a backup, and validates the repaired project in an isolated Docker environment.



\## Key Features



\- \*\*Project Inspection:\*\* Scans Python project files while excluding virtual environments and generated folders.

\- \*\*Bug Detection:\*\* Detects supported Python syntax and encoding errors.

\- \*\*AI-Powered Analysis:\*\* Uses Google Gemini to explain the root cause and propose corrected code.

\- \*\*Risk Assessment:\*\* Evaluates proposed changes using code similarity, syntax validation, and removed function/class checks.

\- \*\*Autonomous Repair:\*\* Applies eligible low-risk repairs without requiring manual approval.

\- \*\*Backup and Recovery:\*\* Creates backups before modifying source files.

\- \*\*Docker Validation:\*\* Runs syntax checks and available pytest tests inside an isolated container.

\- \*\*Approval Controls:\*\* Supports manual approval and rejection workflows.

\- \*\*Emergency Kill Switch:\*\* Blocks new repair runs when activated.

\- \*\*Audit Trail:\*\* Records repair activity and validation results.



\## Technology Stack



\- Python 3.11

\- Flask

\- Google Gemini API

\- Docker

\- Pytest

\- HTML, CSS, JavaScript



\## Project Workflow



1\. Inspect the selected Python project.

2\. Detect supported syntax or encoding issues.

3\. Send the relevant source code for AI analysis.

4\. Receive the proposed correction and explanation.

5\. Evaluate the repair risk.

6\. Create a backup of the original file.

7\. Apply an eligible repair.

8\. Validate the project in Docker.

9\. Keep the repair if validation passes; otherwise roll back.

10\. Record the execution result.



\## Requirements



\- Python 3.11 or later

\- Docker Desktop

\- Google Gemini API key

\- Git



\## Setup



\### 1. Clone the repository



```bash

git clone https://github.com/Sruthi007916/AGENTWARE-2026.git

cd AGENTWARE-2026

```



\### 2. Create and activate a virtual environment



Windows PowerShell:



```powershell

python -m venv .venv

.\\.venv\\Scripts\\Activate.ps1

```



\### 3. Install dependencies



```bash

pip install -r requirements.txt

```



\### 4. Configure the Gemini API key



Create a `.env` file in the project root:



```env

GEMINI\_API\_KEY=your\_gemini\_api\_key

```



Never commit your `.env` file or expose your API key.



\### 5. Start Docker Desktop



Ensure Docker Desktop is running before using sandbox validation.



\### 6. Start the application



```bash

python -m app.app

```



Open:



```text

http://127.0.0.1:5000

```



\## Run Tests



Run the project's automated tests:



```bash

python -m pytest demo\_project/tests tests -q

```



Run the Docker sandbox validation:



```bash

python -c "from agent.sandbox\_runner import run\_in\_sandbox; import json; print(json.dumps(run\_in\_sandbox('demo\_project'), indent=2))"

```



\## Safety and Reliability



\- Docker validation runs with network access disabled.

\- The project directory is mounted read-only inside the validation container.

\- Container resource limits and privilege restrictions are applied.

\- Backups are created before repairs.

\- Failed validation triggers rollback.

\- High-risk changes are not automatically applied.

\- Manual approval, rejection, and emergency kill-switch controls are available.



Risk scoring is a heuristic, not a guarantee of semantic correctness. The current detector focuses on supported Python syntax and encoding errors; it does not claim to identify every runtime or logical bug.



\## Repository Structure



```text

AGENTWARE-2026/

├── agent/

├── app/

├── demo\_project/

├── demo\_project\_auto\_test/

├── docs/

├── sandbox/

├── static/

├── templates/

├── tests/

├── tools/

├── .gitignore

├── LICENSE

├── README.md

└── requirements.txt

```



\## Current Validation Evidence



The development test suite has passed locally. A dedicated repair fixture has also passed its test inside the Docker sandbox.



Official AGENTWARE Trap Pack results will be added after the official test pack is obtained and executed.



\## Limitations



\- Current automated bug detection is focused on Python syntax and encoding errors.

\- AI-generated repairs require validation and may not resolve every logical defect.

\- Risk scoring is heuristic-based.

\- Gemini availability and API quotas may affect analysis.



\## License



This project is licensed under the MIT License. See \[LICENSE](LICENSE).



\## Project



GitHub: https://github.com/Sruthi007916/AGENTWARE-2026
