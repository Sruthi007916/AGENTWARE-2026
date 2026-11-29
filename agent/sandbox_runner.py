
import docker
from pathlib import Path


IMAGE_NAME = "autofix-ai-runner:latest"


def run_in_sandbox(project_path: str, timeout: int = 90) -> dict:
    root = Path(project_path).resolve()

    if not root.is_dir():
        return {
            "status": "error",
            "message": "Invalid project directory."
        }

    client = None
    container = None

    try:
        print("Connecting to Docker Desktop...")

        client = docker.from_env(timeout=30)
        client.ping()

        print("Docker connected successfully.")

        client.images.get(IMAGE_NAME)
        print("AutoFix AI custom image found.")


        check_command = (
            "python -c '"
            "import ast,pathlib; "
            "root=pathlib.Path(\"/workspace\"); "
            "skip={\".git\",\".venv\",\"venv\","
            "\"__pycache__\",\"node_modules\"}; "
            "files=[p for p in root.rglob(\"*.py\") "
            "if not skip.intersection(p.parts)]; "
            "[ast.parse(p.read_text(encoding=\"utf-8-sig\"),"
            "filename=str(p)) for p in files]; "
            "print(\"Syntax validation passed:\",len(files),\"files\")"
            "' && "
            "if find /workspace "
            "-type d \\( -name .git -o -name .venv "
            "-o -name venv -o -name __pycache__ "
            "-o -name node_modules \\) -prune -o "
            "-type f \\( -name 'test_*.py' "
            "-o -name '*_test.py' \\) -print -quit "
            "| grep -q .; then "
            "python -m pytest -q -p no:cacheprovider /workspace; "
            "else echo 'No test files found. Syntax check completed.'; "
            "fi"
        )


        print("Starting isolated container...")

        container = client.containers.run(
            image=IMAGE_NAME,
            command=["sh", "-c", check_command],
            volumes={
                str(root): {
                    "bind": "/workspace",
                    "mode": "ro"
                }
            },
            working_dir="/workspace",
            network_disabled=True,
            mem_limit="512m",
            nano_cpus=1000000000,
            read_only=True,
            pids_limit=100,
            security_opt=["no-new-privileges:true"],
            cap_drop=["ALL"],
            tmpfs={
                "/tmp": "rw,noexec,nosuid,size=64m"
            },
            detach=True,
            auto_remove=False
        )

        print("Running project validation and tests...")

        try:
            result = container.wait(timeout=timeout)

            output = container.logs().decode(
                "utf-8",
                errors="replace"
            )

            exit_code = result.get("StatusCode", 1)

            return {
                "status": "success" if exit_code == 0 else "failed",
                "exit_code": exit_code,
                "output": output
            }

        except Exception as error:
            try:
                container.kill()
            except docker.errors.APIError:
                pass

            return {
                "status": "timeout",
                "message": str(error)
            }

    except Exception as error:
        return {
            "status": "error",
            "message": str(error)
        }

    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except docker.errors.APIError:
                pass

        if client is not None:
            client.close()


if __name__ == "__main__":
    print("Starting AutoFix AI Sandbox...\n")

    result = run_in_sandbox(".")

    print("\nSandbox Result")
    print("-------------------------")

    for key, value in result.items():
        print(f"{key}: {value}")

