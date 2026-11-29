
import json
import os
import re
import difflib
from pathlib import Path
from datetime import datetime

try:
    from .bug_detector import detect_bugs
    from .bug_analyzer import analyze_bugs
    from .repair_engine import apply_repair
    from .sandbox_runner import run_in_sandbox
except ImportError:
    from bug_detector import detect_bugs
    from bug_analyzer import analyze_bugs
    from repair_engine import apply_repair
    from sandbox_runner import run_in_sandbox


def write_audit_log(project_path: Path, event: dict):
    log_dir = project_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "autofix_audit.jsonl"
    event["timestamp"] = datetime.now().isoformat()

    with log_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event) + "\n")


def rollback_repairs(project_path: Path, repairs: list):
    for repair in reversed(repairs):
        backup = (project_path / repair["backup"]).resolve()
        target = (project_path / repair["file"]).resolve()

        if not backup.is_relative_to(project_path):
            continue

        if not target.is_relative_to(project_path):
            continue

        if backup.is_file():
            temporary = target.with_name(target.name + ".restore")
            temporary.write_bytes(backup.read_bytes())
            os.replace(temporary, target)


def assess_repair_risk(original_code: str, corrected_code: str) -> dict:
    """
    Estimate repair risk using source similarity and
    preservation of existing functions and classes.
    """

    original_symbols = set(
        re.findall(
            r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)|"
            r"^\s*class\s+([A-Za-z_]\w*)",
            original_code,
            re.MULTILINE
        )
    )

    corrected_symbols = set(
        re.findall(
            r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)|"
            r"^\s*class\s+([A-Za-z_]\w*)",
            corrected_code,
            re.MULTILINE
        )
    )

    original_symbols = {
        name for pair in original_symbols for name in pair if name
    }

    corrected_symbols = {
        name for pair in corrected_symbols for name in pair if name
    }

    removed_symbols = sorted(
        original_symbols - corrected_symbols
    )

    similarity = difflib.SequenceMatcher(
        None,
        original_code.splitlines(),
        corrected_code.splitlines()
    ).ratio()

    risk_score = round((1 - similarity) * 100)

    if removed_symbols:
        risk_score = min(100, risk_score + 60)

    if risk_score < 20:
        risk_level = "Low"
    elif risk_score < 50:
        risk_level = "Medium"
    else:
        risk_level = "High"

    diff = list(difflib.unified_diff(
        original_code.splitlines(),
        corrected_code.splitlines(),
        fromfile="original",
        tofile="proposed_repair",
        lineterm=""
    ))

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "similarity_percent": round(similarity * 100, 2),
        "removed_functions_or_classes": removed_symbols,
        "safe_to_apply": risk_score < 50 and not removed_symbols,
        "patch_preview": "\n".join(diff)
    }


def run_autofix(project_path: str, max_attempts: int = 3) -> dict:
    root = Path(project_path).resolve()

    if not root.is_dir():
        return {
            "status": "error",
            "message": "Invalid project directory."
        }

    if not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
        return {
            "status": "error",
            "message": "max_attempts must be between 1 and 5."
        }

    for attempt in range(1, max_attempts + 1):
        print(f"\nAutoFix Attempt {attempt}/{max_attempts}")

        issues = detect_bugs(str(root))

        write_audit_log(root, {
            "event": "bug_detection",
            "attempt": attempt,
            "issue_count": len(issues),
            "issues": issues
        })

        if not issues:
            return {
                "status": "success",
                "message": "No Python syntax errors detected.",
                "attempts": attempt - 1,
                "issues": [],
                "analysis": [],
                "repairs": [],
                "sandbox": None
            }

        print(f"Found {len(issues)} issue(s).")
        print("Analyzing bugs with Gemini...")

        try:
            analysis_result = analyze_bugs(issues, str(root))

        except Exception as error:
            write_audit_log(root, {
                "event": "gemini_analysis_failed",
                "attempt": attempt,
                "error": str(error)
            })

            return {
                "status": "error",
                "message": f"Gemini analysis failed: {error}",
                "issues": issues,
                "attempts": attempt
            }

        analyses = analysis_result.get("analysis", [])

        if not isinstance(analyses, list) or not analyses:
            return {
                "status": "error",
                "message": analysis_result.get(
                    "message",
                    "Gemini did not return valid repair instructions."
                ),
                "issues": issues,
                "analysis": analysis_result,
                "attempts": attempt
            }

        applied_repairs = []
        patch_previews = []
        risk_assessments = []

        for item in analyses:
            if not isinstance(item, dict):
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "error",
                    "message": "Invalid repair instruction from Gemini."
                }

            file_path = item.get("file")
            corrected_code = item.get("corrected_code")

            if not file_path or not isinstance(corrected_code, str):
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "error",
                    "message": "Gemini response is missing file or corrected code."
                }

            target = (root / file_path).resolve()

            if not target.is_relative_to(root) or not target.is_file():
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": "Invalid repair file path."
                }

            try:
                original_code = target.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError) as error:
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": f"Unable to read original source: {error}"
                }

            corrected_code = corrected_code.strip()

            if corrected_code.startswith("```"):
                lines = corrected_code.splitlines()

                if lines and lines[0].startswith("```"):
                    lines = lines[1:]

                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]

                corrected_code = "\n".join(lines)

            # Assess the proposed change before modifying the file.
            risk = assess_repair_risk(
                original_code,
                corrected_code
            )

            risk_record = {
                "file": file_path,
                "risk_score": risk["risk_score"],
                "risk_level": risk["risk_level"],
                "similarity_percent": risk["similarity_percent"],
                "removed_functions_or_classes": (
                    risk["removed_functions_or_classes"]
                ),
                "safe_to_apply": risk["safe_to_apply"]
            }

            risk_assessments.append(risk_record)

            patch_previews.append({
                "file": file_path,
                "original_code": original_code,
                "corrected_code": corrected_code,
                "diff": risk["patch_preview"]
            })

            write_audit_log(root, {
                "event": "risk_assessment",
                "attempt": attempt,
                **risk_record
            })

            print(
                f"Repair risk for {file_path}: "
                f"{risk['risk_level']} "
                f"({risk['risk_score']}/100)"
            )

            # Reject high-risk changes instead of applying them.
            if not risk["safe_to_apply"]:
                rollback_repairs(root, applied_repairs)

                return {
                    "status": "repair_rejected",
                    "message": (
                        "High-risk repair rejected. "
                        "Original files were not modified."
                    ),
                    "issues": issues,
                    "analysis": analyses,
                    "risk_assessments": risk_assessments,
                    "patch_previews": patch_previews,
                    "attempts": attempt
                }

            print(f"Applying low-risk repair to {file_path}...")

            result = apply_repair(
                str(root),
                file_path,
                corrected_code
            )

            write_audit_log(root, {
                "event": "repair_attempt",
                "attempt": attempt,
                "file": file_path,
                "result": result
            })

            if result.get("status") != "success":
                rollback_repairs(root, applied_repairs)

                return {
                    "status": "repair_rejected",
                    "message": result.get("message"),
                    "file": file_path,
                    "analysis": analyses,
                    "risk_assessments": risk_assessments,
                    "patch_previews": patch_previews
                }

            applied_repairs.append(result)

        if not applied_repairs:
            return {
                "status": "error",
                "message": "No repairs were applied."
            }

        print("Repairs applied. Starting Docker validation...")

        sandbox_result = run_in_sandbox(str(root))

        write_audit_log(root, {
            "event": "sandbox_validation",
            "attempt": attempt,
            "result": sandbox_result
        })

        if sandbox_result.get("status") != "success":
            rollback_repairs(root, applied_repairs)

            return {
                "status": "validation_failed",
                "message": (
                    "Sandbox validation failed. "
                    "Original files restored."
                ),
                "issues": issues,
                "analysis": analyses,
                "repairs": applied_repairs,
                "risk_assessments": risk_assessments,
                "patch_previews": patch_previews,
                "sandbox": sandbox_result,
                "attempts": attempt
            }

        remaining_issues = detect_bugs(str(root))

        if not remaining_issues:
            return {
                "status": "success",
                "message": (
                    "Bugs repaired and Docker validation passed."
                ),
                "attempts": attempt,
                "issues": issues,
                "analysis": analyses,
                "repairs": applied_repairs,
                "risk_assessments": risk_assessments,
                "patch_previews": patch_previews,
                "sandbox": sandbox_result
            }

        rollback_repairs(root, applied_repairs)

        print(
            "Some syntax issues remain. "
            "Original files restored."
        )

    return {
        "status": "failed",
        "message": "Maximum repair attempts reached.",
        "attempts": max_attempts
    }


if __name__ == "__main__":
    print("Starting AutoFix AI Autonomous Controller...\n")

    print(json.dumps(
        run_autofix("demo_project"),
        indent=4
    ))

