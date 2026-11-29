
import json
from pathlib import Path

try:
    from .gemini_client import ask_gemini
except ImportError:
    from gemini_client import ask_gemini


def analyze_bugs(issues: list, project_path: str) -> dict:
    if not issues:
        return {
            "status": "success",
            "message": "No syntax errors detected.",
            "analysis": []
        }

    root = Path(project_path).resolve()
    source_context = []

    for issue in issues:
        relative_path = issue.get("file")

        if not relative_path:
            continue

        target = (root / relative_path).resolve()

        if not target.is_relative_to(root) or not target.is_file():
            continue

        try:
            source = target.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue

        source_context.append({
            "file": relative_path,
            "original_source_code": source
        })

    prompt = f"""
You are AutoFix AI, an expert Python debugging and code repair agent.

Detected issues:
{json.dumps(issues, indent=4)}

Actual original source code:
{json.dumps(source_context, indent=4)}

Analyze the actual source code and repair only the reported issues.

For every issue, return:
1. file: exact affected filename from the detected issues
2. line: exact reported line number
3. error_type: error category
4. root_cause: precise technical reason
5. evidence: quote or describe the actual source code causing the issue
6. severity: Critical, High, Medium, or Low
7. impact: what could happen if not fixed
8. suggested_fix: proposed correction
9. fix_explanation: why the correction solves the problem
10. corrected_code: complete corrected contents of the original file

STRICT REPAIR RULES:
- You MUST use the supplied original source code.
- Preserve every existing function, class, variable, import, and intended behavior unless a change is necessary to fix the reported issue.
- Never replace the program with an unrelated example.
- Never remove a function just to make syntax validation pass.
- Do not invent new application behavior.
- For broken_app.py, preserve calculate_total(price, quantity) and its multiplication behavior.
- The corrected file must satisfy the existing tests where their expectations are consistent with the original code.
- If you cannot safely repair the file, return an error instead of inventing code.
- Return complete corrected file contents.
- Return valid JSON only. No Markdown fences.

Required JSON structure:
{{
  "analysis": [
    {{
      "file": "exact filename",
      "line": 1,
      "error_type": "SyntaxError",
      "root_cause": "technical reason",
      "evidence": "actual source evidence",
      "severity": "High",
      "impact": "possible impact",
      "suggested_fix": "correction",
      "fix_explanation": "why it works",
      "corrected_code": "complete corrected source code"
    }}
  ]
}}
"""

    response = ask_gemini(prompt)

    try:
        result = json.loads(response)

        if not isinstance(result, dict):
            raise ValueError("Response must be a JSON object.")

        analyses = result.get("analysis")

        if not isinstance(analyses, list) or not analyses:
            raise ValueError("Missing analysis list.")

        issue_files = {item.get("file") for item in issues}

        for item in analyses:
            if not isinstance(item, dict):
                raise ValueError("Invalid analysis item.")

            if item.get("file") not in issue_files:
                raise ValueError("Gemini returned an unexpected filename.")

            if not isinstance(item.get("corrected_code"), str):
                raise ValueError("Corrected code is missing.")

            if not item["corrected_code"].strip():
                raise ValueError("Corrected code is empty.")

        return result

    except (json.JSONDecodeError, ValueError) as error:
        return {
            "status": "error",
            "message": f"Gemini returned an invalid repair response: {error}",
            "raw_response": response
        }


if __name__ == "__main__":
    sample_issues = [
        {
            "file": "broken_app.py",
            "type": "SyntaxError",
            "line": 1,
            "message": "expected ':'"
        }
    ]

    print(json.dumps(
        analyze_bugs(sample_issues, "demo_project"),
        indent=4
    ))


