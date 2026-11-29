
import ast
from pathlib import Path


def detect_bugs(project_path: str) -> list:
    root = Path(project_path).resolve()
    issues = []

    ignored_dirs = {
        ".git", ".venv", "venv",
        "__pycache__", "node_modules"
    }

    for current_root, dirs, filenames in __import__("os").walk(root):
        dirs[:] = [
            d for d in dirs if d not in ignored_dirs
        ]

        for filename in filenames:
            if not filename.endswith(".py"):
                continue

            file_path = Path(current_root) / filename

            try:
                source = file_path.read_text(
                    encoding="utf-8-sig"
                )

                ast.parse(source, filename=str(file_path))

            except SyntaxError as error:
                issues.append({
                    "file": str(file_path.relative_to(root)),
                    "type": "SyntaxError",
                    "line": error.lineno,
                    "message": error.msg
                })

            except UnicodeDecodeError:
                issues.append({
                    "file": str(file_path.relative_to(root)),
                    "type": "EncodingError",
                    "line": None,
                    "message": "Unable to read file as UTF-8"
                })

    return issues


if __name__ == "__main__":
    import json

    results = detect_bugs(".")

    print(json.dumps({
        "total_issues": len(results),
        "issues": results
    }, indent=4))
