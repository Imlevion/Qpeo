"""Deterministic, local smoke tests. No inference or provider login."""
import ast
from pathlib import Path
import subprocess
import sys
import tempfile
import os

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT/"qpeo-universal.py", ROOT/"qpeo-web.py", ROOT/"qpeo-updater.py", *sorted((ROOT/"devtools").glob("*.py"))):
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
checks = [
    ["qpeo-universal.py", "--self-test"],
    ["devtools/test_batch.py"],
    ["devtools/test_updater.py"],
    ["devtools/test_direct_http.py"],
    ["devtools/test_link_desk.py"],
    ["devtools/test_phone_trial.py"],
    ["devtools/test_webmcp_trial.py"],
    ["devtools/test_webmcp_workspace.py"],
    ["devtools/test_remote_trial.py"],
    ["devtools/test_remote_project.py"],
    ["devtools/test_chat_launcher.py"],
    ["devtools/test_large_project.py"],
    ["devtools/test_panel.py"],
    ["devtools/test_panel_ui.py"],
    ["devtools/test_web.py"],
    ["devtools/test_approval.py"],
    ["devtools/test_context.py"],
    ["devtools/test_visual_feedback.py"],
    ["devtools/test_external_runtime.py"],
]
with tempfile.TemporaryDirectory(prefix="qpeo-check-") as home:
    env = dict(os.environ, HOME=home, PYTHONDONTWRITEBYTECODE="1")
    for check in checks:
        subprocess.run([sys.executable, *check], cwd=ROOT, env=env, check=True, timeout=120)
print("Qpeo offline checks: PASS")
