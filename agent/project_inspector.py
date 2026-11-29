import os
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "venv",
    "node_modules",
    ".idea"
}

ALLOWED_FILES = {
    ".py",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".md"
}


def inspect_project(project_path: str) -> dict:
    root = Path(project_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Invalid project directory")

    files = []

    for current_root, dirs, filenames in os.walk(root):
        dirs[:] = sorted(
            d for d in dirs if d not in IGNORED_DIRS
        )

        for filename in sorted(filenames):
            file_path = Path(current_root) / filename

            if file_path.suffix.lower() in ALLOWED_FILES:
                files.append({
                    "name": filename,
                    "path": str(file_path.relative_to(root)),
                    "extension": file_path.suffix.lower()
                })

    return {
        "project_name": root.name,
        "project_path": str(root),
        "total_files": len(files),
        "files": files
    }


if __name__ == "__main__":
    import json

    result = inspect_project(".")

    print(json.dumps(result, indent=4))