"""Subprocess runner with SSE output streaming for the Tools UI."""
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_script(cmd: list[str]) -> Generator[str, None, None]:
    """Launch cmd as subprocess, yielding stdout+stderr as SSE-formatted events.

    Yields lines as 'data: <line>\\n\\n'. Blank lines are suppressed.
    Terminates with 'data: [DONE]\\n\\n' on exit 0 or
    'data: [ERROR:<code>]\\n\\n' on non-zero exit.
    """
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            cwd=str(PROJECT_ROOT),
        )
    except (FileNotFoundError, PermissionError, OSError) as exc:
        yield f"data: ERROR: {exc}\n\n"
        yield "data: [ERROR:1]\n\n"
        return

    if proc.stdout is None:
        yield "data: ERROR: subprocess stdout unavailable\n\n"
        yield "data: [ERROR:1]\n\n"
        return
    for line in iter(proc.stdout.readline, ""):
        stripped = line.rstrip("\n")
        if stripped:
            yield f"data: {stripped}\n\n"

    proc.wait()
    if proc.returncode == 0:
        yield "data: [DONE]\n\n"
    else:
        yield f"data: [ERROR:{proc.returncode}]\n\n"
