
from pathlib import Path

from agent.bug_detector import detect_bugs
from agent.repair_engine import apply_repair


def test_bug_detector_finds_syntax_error(tmp_path):
    project = tmp_path / "demo"
    project.mkdir()

    broken_file = project / "broken.py"
    broken_file.write_text(
        "def greet(\n    print('Hello')\n",
        encoding="utf-8"
    )

    issues = detect_bugs(str(project))

    assert len(issues) == 1
    assert issues[0]["type"] == "SyntaxError"


def test_repair_engine_creates_backup(tmp_path):
    project = tmp_path / "demo"
    project.mkdir()

    source_file = project / "sample.py"
    source_file.write_text(
        "print('Old code')\n",
        encoding="utf-8"
    )

    result = apply_repair(
        str(project),
        "sample.py",
        "print('Repaired code')\n"
    )

    assert result["status"] == "success"
    assert source_file.read_text(encoding="utf-8") == (
        "print('Repaired code')\n"
    )

    backup_file = project / result["backup"]
    assert backup_file.exists()
    assert backup_file.read_text(encoding="utf-8") == (
        "print('Old code')\n"
    )
