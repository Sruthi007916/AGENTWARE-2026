
import ast
import os
from pathlib import Path
from datetime import datetime


def apply_repair(
    project_path: str,
    relative_file_path: str,
    corrected_code: str
) -> dict:

    root = Path(project_path).resolve()
    target = (root / relative_file_path).resolve()

    # Prevent files outside the project from being modified
    if not target.is_relative_to(root):
        return {
            "status": "rejected",
            "message": "File path is outside the project."
        }

    if not target.is_file() or target.suffix.lower() != ".py":
        return {
            "status": "rejected",
            "message": "Only existing Python files can be repaired."
        }

    if not isinstance(corrected_code, str) or not corrected_code.strip():
        return {
            "status": "rejected",
            "message": "Corrected code is empty."
        }

    # Validate corrected code before changing the original
    try:
        ast.parse(corrected_code)

    except SyntaxError as error:
        return {
            "status": "rejected",
            "message": "Corrected code contains syntax errors.",
            "line": error.lineno,
            "error": error.msg
        }

    # Create backup
    backup_dir = root / "logs" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_file = backup_dir / f"{target.stem}_{timestamp}.bak"

    original_content = target.read_bytes()
    backup_file.write_bytes(original_content)

    # Write repaired code using a temporary file
    temp_file = target.with_name(target.name + ".tmp")

    try:
        with open(temp_file, "w", encoding="utf-8") as file:
            file.write(corrected_code)

        os.replace(temp_file, target)

        return {
            "status": "success",
            "file": relative_file_path,
            "backup": str(backup_file.relative_to(root)),
            "message": "Repair applied successfully."
        }

    except OSError as error:
        if temp_file.exists():
            temp_file.unlink()

        return {
            "status": "error",
            "message": str(error)
        }


if __name__ == "__main__":
    print("AutoFix AI Repair Engine is ready.")
    print("Repairs require valid Python code and an automatic backup.")
