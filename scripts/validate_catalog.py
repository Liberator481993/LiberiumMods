#!/usr/bin/env python3
"""Validate the Liberium Mods catalog and first-party payload integrity."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "catalog" / "catalog.json"
ALLOWED_HOSTS = {
    "app.arzmod.com",
    "raw.githubusercontent.com",
    "github.com",
    "githubusercontent.com",
    "cdn.jsdelivr.net",
}
errors: list[str] = []


def fail(message: str) -> None:
    errors.append(message)


def valid_script_url(value: str) -> bool:
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    host_ok = host in ALLOWED_HOSTS or host.endswith(".githubusercontent.com")
    return parsed.scheme == "https" and host_ok and parsed.path.lower().endswith((".lua", ".txt"))


catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
if catalog.get("schemaVersion") != 1:
    fail("schemaVersion must be 1")
if not isinstance(catalog.get("catalogVersion"), int):
    fail("catalogVersion must be an integer")
items = catalog.get("items")
if not isinstance(items, list):
    fail("items must be an array")
    items = []

seen: set[str] = set()
first_party = 0
system_tools = 0
direct = 0
for index, item in enumerate(items):
    label = f"items[{index}]"
    item_id = item.get("id")
    if not isinstance(item_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", item_id):
        fail(f"{label}: invalid id")
    elif item_id in seen:
        fail(f"{label}: duplicate id {item_id}")
    else:
        seen.add(item_id)

    source = item.get("source") or {}
    source_type = source.get("type")
    download_url = source.get("downloadUrl")
    if download_url:
        direct += 1
        if not valid_script_url(download_url):
            fail(f"{label}: downloadUrl is not an allowed public HTTPS Lua/TXT URL")

    if source_type in ("liberium", "system"):
        if source_type == "liberium":
            first_party += 1
        else:
            system_tools += 1
        rel = source.get("filePath", "")
        if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            fail(f"{label}: unsafe or missing first-party filePath")
            continue
        file_path = (ROOT / rel).resolve()
        if ROOT.resolve() not in file_path.parents:
            fail(f"{label}: filePath escapes repository")
            continue
        if not file_path.is_file():
            fail(f"{label}: first-party file is missing: {rel}")
            continue
        expected = source.get("sha256", "").lower()
        actual = hashlib.sha256(file_path.read_bytes()).hexdigest()
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            fail(f"{label}: missing/invalid SHA-256")
        elif actual != expected:
            fail(f"{label}: SHA-256 mismatch for {rel}: expected {expected}, actual {actual}")
        if not source.get("fileName", "").lower().endswith((".lua", ".txt")):
            fail(f"{label}: first-party fileName must end in .lua or .txt")
    elif source_type == "external":
        if not source.get("listingUrl", "").startswith("https://"):
            fail(f"{label}: external item needs an HTTPS listingUrl")
    else:
        fail(f"{label}: unsupported source.type {source_type!r}")

store_page = ROOT / "store" / "index.html"
if not store_page.is_file():
    fail("store/index.html is missing")
else:
    page = store_page.read_text(encoding="utf-8")
    for marker in ("window.app=", "downloadFile", "isModInstalled", "setModInstalled", "JSON.stringify(payload)"):
        if marker not in page:
            fail(f"store/index.html is missing bridge marker: {marker}")

probe_path = ROOT / "store" / "16kb.rofl"
try:
    probe = json.loads(probe_path.read_text(encoding="utf-8"))
    if probe.get("hash") != "5aa4731d5d84e09e2f7e7141e560104f":
        fail("store/16kb.rofl has the wrong Script Manager probe hash")
except Exception as exc:
    fail(f"store/16kb.rofl is invalid JSON: {exc}")

if not (ROOT / "scripts" / "tools" / "LiberiumStore_Installer.lua").is_file():
    fail("Liberium Store installer is missing")
if not (ROOT / ".github" / "workflows" / "pages.yml").is_file():
    fail("GitHub Pages workflow is missing")

if errors:
    print("Liberium Mods validation failed:")
    for error in errors:
        print(" -", error)
    sys.exit(1)

print(f"Liberium Mods OK: {len(items)} entries, {direct} direct downloads, {first_party} personal script(s), {system_tools} system tool(s).")
