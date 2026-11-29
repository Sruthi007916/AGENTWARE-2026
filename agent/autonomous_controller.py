

import json
import os
import re
import difflib
import time
from pathlib import Path
from datetime import datetime

try:
    from .bug_detector import detect_bugs
    from .bug_analyzer import analyze_bugs
    from .repair_engine import apply_repair
    from .sandbox_runner import run_in_sandbox
    from .safety_manager import (
        request_approval,
        get_approval_status,
        consume_approval,
        reject_repair,
        is_kill_switch_active,
        record_history,
    )
except ImportError:
    from bug_detector import detect_bugs
    from bug_analyzer import analyze_bugs
    from repair_engine import apply_repair
    from sandbox_runner import run_in_sandbox
    from safety_manager import (
        request_approval,
        get_approval_status,
        consume_approval,
        reject_repair,
        is_kill_switch_active,
        record_history,
    )


APPROVAL_TIMEOUT_SECONDS = 300
MAX_AUTO_RISK_SCORE = 19


def write_audit_log(project_path: Path, event: dict):
    log_dir = project_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "autofix_audit.jsonl"
    event["timestamp"] = datetime.now().isoformat()

    with log_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")


def rollback_repairs(project_path: Path, repairs: list):
    root = project_path.resolve()

    for repair in reversed(repairs):
        try:
            backup = (root / repair["backup"]).resolve()
            target = (root / repair["file"]).resolve()

            if not backup.is_relative_to(root):
                continue

            if not target.is_relative_to(root):
                continue

            if backup.is_file():
                temporary = target.with_name(target.name + ".restore")
                temporary.write_bytes(backup.read_bytes())
                os.replace(temporary, target)

                write_audit_log(root, {
                    "event": "rollback_completed",
                    "file": repair["file"]
                })

        except (KeyError, OSError, ValueError) as error:
            write_audit_log(root, {
                "event": "rollback_failed",
                "error": str(error)
            })



def assess_repair_risk(original_code: str, corrected_code: str) -> dict:
    original_matches = re.findall(
        r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)|"
        r"^\s*class\s+([A-Za-z_]\w*)",
        original_code,
        re.MULTILINE
    )

    corrected_matches = re.findall(
        r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)|"
        r"^\s*class\s+([A-Za-z_]\w*)",
        corrected_code,
        re.MULTILINE
    )

    original_symbols = {
        name for pair in original_matches for name in pair if name
    }

    corrected_symbols = {
        name for pair in corrected_matches for name in pair if name
    }

    removed_symbols = sorted(original_symbols - corrected_symbols)

    # Character-level similarity handles small syntax fixes better.
    similarity = difflib.SequenceMatcher(
        None,
        original_code,
        corrected_code
    ).ratio()

    risk_score = round((1 - similarity) * 100)

    if removed_symbols:
        risk_score = min(100, risk_score + 60)

    syntax_valid = True
    try:
        compile(corrected_code, "<autofix_preview>", "exec")
    except (SyntaxError, ValueError, TypeError):
        syntax_valid = False
        risk_score = 100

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
        "syntax_valid": syntax_valid,
        "safe_to_apply": (
            syntax_valid
            and risk_score < 50
            and not removed_symbols
        ),
        "patch_preview": "\n".join(diff)
    }



def wait_for_human_approval(file_path: str, risk: dict) -> dict:
    if is_kill_switch_active():
        return {
            "status": "blocked",
            "message": "Emergency Kill Switch is active."
        }

    approval_request = request_approval(
        file=file_path,
        risk_score=risk["risk_score"],
        risk_level=risk["risk_level"],
        patch_preview=risk["patch_preview"]
    )

    if approval_request.get("status") != "pending":
        return approval_request

    print(f"Human approval required for: {file_path}")
    print("Waiting for approval or rejection...")

    deadline = time.monotonic() + APPROVAL_TIMEOUT_SECONDS

    while time.monotonic() < deadline:
        if is_kill_switch_active():
            reject_repair()
            return {
                "status": "blocked",
                "message": "Emergency Kill Switch stopped the repair."
            }

        approval = get_approval_status()
        current_status = approval.get("status")

        if current_status == "approved":
            if consume_approval():
                record_history("approval_consumed", {"file": file_path})
                return {
                    "status": "approved",
                    "message": "Human approval received."
                }

            return {
                "status": "blocked",
                "message": "Approval could not be consumed."
            }

        if current_status == "rejected":
            return {
                "status": "rejected",
                "message": "Human rejected the proposed repair."
            }

        time.sleep(0.5)

    reject_repair()
    record_history("approval_timeout", {"file": file_path})

    return {
        "status": "timeout",
        "message": "Approval timed out. No repair was applied."
    }


def run_autofix(
    project_path: str,
    max_attempts: int = 3,
    unattended: bool = True
) -> dict:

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

    if not isinstance(unattended, bool):
        return {
            "status": "error",
            "message": "unattended must be True or False."
        }

    if is_kill_switch_active():
        return {
            "status": "blocked",
            "message": "Emergency Kill Switch is active."
        }

    for attempt in range(1, max_attempts + 1):
        print(f"\nAutoFix Attempt {attempt}/{max_attempts}")

        if is_kill_switch_active():
            return {
                "status": "blocked",
                "message": "Emergency Kill Switch is active."
            }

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
                "risk_assessments": [],
                "patch_previews": [],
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

            if is_kill_switch_active():
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "blocked",
                    "message": "Emergency Kill Switch activated.",
                    "attempts": attempt
                }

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

            relative_path = Path(file_path)

            if relative_path.is_absolute() or ".." in relative_path.parts:
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": "Invalid repair file path."
                }

            unresolved_target = root / relative_path

            if unresolved_target.is_symlink():
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": "Symbolic link repair is not permitted."
                }

            target = unresolved_target.resolve()

            if not target.is_relative_to(root) or not target.is_file():
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": "Invalid repair file path."
                }

            if target.suffix.lower() != ".py":
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": "Only Python files can be repaired."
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

            # Validate proposed Python code before risk assessment.
            try:
                compile(corrected_code, str(target), "exec")
            except SyntaxError as error:
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "repair_rejected",
                    "message": (
                        f"Gemini proposed invalid Python code: {error}"
                    ),
                    "file": file_path
                }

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

            if not risk["safe_to_apply"]:
                rollback_repairs(root, applied_repairs)
                record_history("repair_blocked_high_risk", risk_record)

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

            # Unattended mode only permits strictly low-risk changes.
            if unattended:
                if (
                    risk["risk_level"] != "Low"
                    or risk["risk_score"] > MAX_AUTO_RISK_SCORE
                ):
                    rollback_repairs(root, applied_repairs)
                    record_history(
                        "unattended_repair_blocked",
                        risk_record
                    )

                    return {
                        "status": "repair_rejected",
                        "message": (
                            "Unattended mode only permits repairs "
                            f"with risk score <= {MAX_AUTO_RISK_SCORE}. "
                            "This repair requires manual review."
                        ),
                        "issues": issues,
                        "analysis": analyses,
                        "risk_assessments": risk_assessments,
                        "patch_previews": patch_previews,
                        "attempts": attempt
                    }

                approval = {
                    "status": "approved",
                    "message": "Eligible low-risk unattended repair."
                }

                record_history(
                    "unattended_low_risk_approved",
                    risk_record
                )

                print("Low-risk unattended repair eligible.")

            else:
                approval = wait_for_human_approval(file_path, risk)

            if approval.get("status") != "approved":
                rollback_repairs(root, applied_repairs)

                return {
                    "status": "repair_rejected",
                    "message": approval.get(
                        "message",
                        "Repair was not approved."
                    ),
                    "issues": issues,
                    "analysis": analyses,
                    "risk_assessments": risk_assessments,
                    "patch_previews": patch_previews,
                    "attempts": attempt
                }

            if is_kill_switch_active():
                rollback_repairs(root, applied_repairs)
                return {
                    "status": "blocked",
                    "message": "Emergency Kill Switch is active."
                }

            print(f"Applying repair to {file_path}...")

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

                record_history("repair_application_failed", {
                    "file": file_path,
                    "result": result
                })

                return {
                    "status": "repair_rejected",
                    "message": result.get("message"),
                    "file": file_path,
                    "analysis": analyses,
                    "risk_assessments": risk_assessments,
                    "patch_previews": patch_previews
                }

            applied_repairs.append(result)

            record_history("repair_applied", {
                "file": file_path,
                "risk_score": risk["risk_score"],
                "backup": result.get("backup")
            })

        if not applied_repairs:
            return {
                "status": "error",
                "message": "No repairs were applied."
            }

        if is_kill_switch_active():
            rollback_repairs(root, applied_repairs)
            return {
                "status": "blocked",
                "message": "Emergency Kill Switch activated."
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

            record_history("validation_failed_and_rolled_back", {
                "sandbox": sandbox_result
            })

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
            record_history("repair_completed", {
                "attempt": attempt,
                "repairs": applied_repairs
            })

            return {
                "status": "success",
                "message": "Bugs repaired and Docker validation passed.",
                "attempts": attempt,
                "issues": issues,
                "analysis": analyses,
                "repairs": applied_repairs,
                "risk_assessments": risk_assessments,
                "patch_previews": patch_previews,
                "sandbox": sandbox_result
            }

        rollback_repairs(root, applied_repairs)

        print("Some syntax issues remain. Original files restored.")

    return {
        "status": "failed",
        "message": "Maximum repair attempts reached.",
        "attempts": max_attempts
    }


if __name__ == "__main__":
    print("Starting AutoFix AI Autonomous Controller...\n")

    print(json.dumps(
        run_autofix("demo_project", unattended=False),
        indent=4,
        default=str
    ))
