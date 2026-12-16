"""Runs one Claude redraft exactly as Inkling does and writes the outcome (including errors) to tests/cli_probe.txt."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from inkling.legal_ai import _env, find_cli  # noqa: E402

cli = find_cli()
out = [f"cli: {cli}", f"time: {time.ctime()}", "env CLAUDE/ANTHROPIC vars: " + ", ".join(k for k in os.environ if "CLAUDE" in k or "ANTHROPIC" in k)]
p = subprocess.run([cli, "-p", "--model", "opus", "--output-format", "text"], input="Reply with the single word OK.", capture_output=True,
                   text=True, encoding="utf-8", timeout=120, cwd=os.environ.get("TEMP"), env=_env())
out += [f"code: {p.returncode}", "stdout: " + (p.stdout or "")[:500], "stderr: " + (p.stderr or "")[:1500]]
with open(os.path.join(ROOT, "tests", "cli_probe.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
