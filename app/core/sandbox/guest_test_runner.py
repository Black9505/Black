"""Guest test runner script for Windows Sandbox.

This script is executed INSIDE the sandbox VM. It copies the project,
installs dependencies from the wheelhouse, and runs unittest discover.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

source = Path(r"C:\SandboxProject")
work = Path(r"C:\SandboxWork")
tests = work / "tests"
output_path = Path(r"C:\SandboxOutput\result.json")
python = Path(r"C:\SandboxPython\python.exe")
wheelhouse = Path(r"C:\SandboxWheelhouse")
ignored_folders = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
}
timeout = 75
install_timeout = 60
max_output = 1_000_000

result = {
    "success": False,
    "status": "FAILED",
    "return_code": None,
    "output": "",
}

try:
    if work.exists():
        shutil.rmtree(work)

    def ignored_names(_directory, names):
        return {name for name in names if name.casefold() in ignored_folders}

    shutil.copytree(
        source,
        work,
        ignore=ignored_names,
    )
    if not tests.is_dir():
        result.update(status="NO_TESTS", output="Tests directory not found.")
    elif not any(tests.rglob("test*.py")):
        result.update(status="NO_TESTS", output="No test*.py files found.")
    else:
        environment = work / ".venv"
        subprocess.run(
            [str(python), "-m", "venv", str(environment)],
            cwd=str(work),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            check=True,
            shell=False,
        )
        test_python = environment / "Scripts" / "python.exe"
        requirements = work / "requirements.txt"
        if requirements.is_file() and wheelhouse.is_dir():
            lines = [
                line.split("#", 1)[0].strip() for line in requirements.read_text(encoding="utf-8-sig").splitlines()
            ]
            if any(lines):
                enriched_requirements = work / "requirements-with-hashes.txt"
                if enriched_requirements.is_file():
                    requirements_file = enriched_requirements
                else:
                    requirements_file = requirements
                installed = subprocess.run(
                    [
                        str(test_python),
                        "-m",
                        "pip",
                        "install",
                        "--disable-pip-version-check",
                        "--no-index",
                        "--require-hashes",
                        "--find-links",
                        str(wheelhouse),
                        "-r",
                        str(requirements_file),
                    ],
                    cwd=str(work),
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=install_timeout,
                    check=False,
                    shell=False,
                )
                if installed.returncode:
                    details = ((installed.stdout or "") + "\n" + (installed.stderr or ""))[-max_output:]
                    result.update(
                        status="DEPENDENCY_INSTALL_FAILED",
                        output=details.strip(),
                    )
                else:
                    result["output"] = ((installed.stdout or "") + "\n" + (installed.stderr or ""))[
                        -max_output:
                    ].strip()

        if result["status"] != "DEPENDENCY_INSTALL_FAILED":
            command = [
                str(test_python),
                "-m",
                "unittest",
                "discover",
                "-s",
                str(tests),
                "-p",
                "test*.py",
                "-v",
            ]

            with tempfile.TemporaryFile() as captured:
                process = subprocess.Popen(
                    command,
                    cwd=str(work),
                    stdout=captured,
                    stderr=subprocess.STDOUT,
                    shell=False,
                )
                try:
                    return_code = process.wait(timeout=timeout)
                    status = "PASSED" if return_code == 0 else "FAILED"
                except subprocess.TimeoutExpired:
                    # Use process.kill() instead of taskkill.exe to avoid
                    # killing a recycled PID if another process grabbed it.
                    try:
                        process.kill()
                    except OSError:
                        pass  # Process already exited
                    try:
                        return_code = process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.wait(timeout=5)
                    status = "TIMEOUT"

                captured.seek(0, os.SEEK_END)
                output_length = captured.tell()
                captured.seek(max(0, output_length - max_output))
                output = captured.read(max_output).decode(
                    "utf-8",
                    errors="replace",
                )
                if output_length > max_output:
                    output = "[Earlier output truncated]\n" + output

            if status == "TIMEOUT":
                output += "\nTest execution timed out."
            result.update(
                success=status == "PASSED",
                status=status,
                return_code=return_code,
                output=output.strip(),
            )
except Exception as error:
    result.update(status="SANDBOX_ERROR", output=str(error))

temporary = output_path.with_suffix(".tmp")
temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
