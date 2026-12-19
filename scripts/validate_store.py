#!/usr/bin/env python3
"""Validate the embedded Liberium store JavaScript syntax."""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / "store" / "index.html").read_text(encoding="utf-8")
match = re.search(r"<script>\s*(.*?)\s*</script>", html, re.DOTALL | re.IGNORECASE)
if not match:
    raise SystemExit("store/index.html has no inline script block")
source = match.group(1)
if r"\n<div class=" in html:
    raise SystemExit("store/index.html contains a literal escaped newline in markup")
required = (
    "taskFiles[task]=file",
    "const file=taskFiles[task]||filename",
    "action:'cancelTask'",
    "stage==='cancelled'",
    "sourceFilter==='Инструменты'",
    "window.app=",
)
for marker in required:
    if marker not in source:
        raise SystemExit(f"store/index.html is missing required behavior: {marker}")
with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as script:
    script.write(source)
    script.flush()
    subprocess.run(["node", "--check", script.name], check=True)
print("Liberium in-game store JavaScript syntax and bridge checks passed.")
