#!/usr/bin/env python3
"""Sync publicly accessible ARZMOD listings into Liberium's catalog.

Only public metadata and download links are indexed. Third-party files are not
mirrored. Every entry keeps its original publisher page and author attribution.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE = "https://app.arzmod.com"
START_PAGES = [BASE + "/mods", BASE + "/modpacks"]
CATALOG = "catalog/catalog.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LiberiumModsCatalog/1.0; +https://github.com/Liberator481993/LiberiumMods)",
    "Accept-Language": "ru,en;q=0.8",
}
TIMEOUT = 15
MAX_LISTING_PAGES = 30


def get(url):
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.url, response.text


def normalize_url(value, base):
    if not value:
        return None
    url = urljoin(base, value.strip())
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "app.arzmod.com":
        return None
    return parsed._replace(fragment="").geturl()


def collect_pages_and_mods():
    """Use Chromium only for the JS-rendered listing; parse detail pages with fast HTTP."""
    found = set()
    queue = list(START_PAGES)
    visited = set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        while queue and len(visited) < MAX_LISTING_PAGES:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            try:
                page.goto(current, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(1200)
                stable_rounds = 0
                for _ in range(16):
                    before = page.locator('a[href*="/mod/"], a[href*="/modpack/"]').count()
                    more = page.get_by_role("button", name=re.compile("ещё|еще|загрузить|показать|more", re.I)).first
                    if more.count():
                        try:
                            more.click(timeout=1800)
                        except Exception:
                            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    else:
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(850)
                    after = page.locator('a[href*="/mod/"], a[href*="/modpack/"]').count()
                    stable_rounds = stable_rounds + 1 if after <= before else 0
                    if stable_rounds >= 3:
                        break
                anchors = page.locator("a[href]").evaluate_all(
                    "els => els.map(a => ({href:a.href, text:(a.innerText||a.textContent||'').trim()}))"
                )
                for anchor in anchors:
                    href = normalize_url(anchor.get("href"), current)
                    if not href:
                        continue
                    path = urlparse(href).path
                    if re.fullmatch(r"/mod/[^/]+/?", path) or re.fullmatch(r"/modpack/[^/]+/?", path):
                        found.add(href)
                    elif path in {"/mods", "/modpacks"} and href not in visited:
                        query = parse_qs(urlparse(href).query)
                        label = (anchor.get("text") or "").lower()
                        if any(key in query for key in ("page", "p")) or any(token in label for token in ("далее", "след", "next", "»", "›")):
                            queue.append(href)
                next_link = page.locator('a:has-text("Следующая"), a:has-text("Далее"), a:has-text("Next")').first
                if next_link.count():
                    href = normalize_url(next_link.get_attribute("href"), current)
                    if href and href not in visited:
                        queue.append(href)
                print(f"Listing {len(visited)}: {current}; discovered {len(found)} mods")
            except Exception as exc:
                print(f"LIST PAGE ERROR {current}: {exc}")
        browser.close()
    return sorted(found)

def extract_download(soup, detail_url):
    for anchor in soup.select("a[href]"):
        label = anchor.get_text(" ", strip=True).lower()
        raw = anchor.get("href")
        if not raw:
            continue
        href = urljoin(detail_url, raw.strip())
        parsed = urlparse(href)
        if parsed.scheme != "https" or href.rstrip("/") == detail_url.rstrip("/"):
            continue
        path = parsed.path.lower()
        if "скачать" in label or "download" in label or "/download/" in path or path.endswith((".lua", ".zip", ".rar", ".7z", ".apk", ".cleo", ".txt")):
            if "/login" not in href.lower():
                return href
    return None


def parse_detail(url):
    try:
        final_url, html = get(url)
        soup = BeautifulSoup(html, "html.parser")
        title_node = soup.find("h1")
        title = title_node.get_text(" ", strip=True) if title_node else ""
        body = soup.get_text("\n", strip=True)
        lines = [line.strip() for line in body.splitlines() if line.strip()]

        author = ""
        for i, line in enumerate(lines):
            if re.match(r"Автор(?: мода| сборки)?\s*:?\s*$", line, re.I):
                if i + 1 < len(lines):
                    author = lines[i + 1].strip()
                break
            if re.match(r"Автор(?: мода| сборки)?\s*:\s*.+", line, re.I):
                author = re.sub(r"^Автор(?: мода| сборки)?\s*:", "", line, flags=re.I).strip()
                break
        if not author:
            match = re.search(r"Автор(?: мода| сборки)?\s*:?\s*([^\n]+)", body, re.I)
            author = match.group(1).strip() if match else "Автор указан на ARZMOD"

        version_match = re.search(r"Версия\s*([0-9][A-Za-z0-9._+-]*)", body, re.I)
        version = version_match.group(1) if version_match else "Последняя"
        description = ""
        for i, line in enumerate(lines):
            if line.lower().rstrip(":") == "описание":
                description = " ".join(lines[i + 1:i + 8]).strip()
                break
        category = "Сборки" if "/modpack/" in urlparse(final_url).path else "Скрипты"
        if any(word in body.lower() for word in ("визуал", "интерфейс")):
            category = "Интерфейс"
        download = extract_download(soup, final_url)
        slug = urlparse(final_url).path.rstrip("/").split("/")[-1].lower()
        return {
            "id": "arzmod-" + slug,
            "name": title or "Мод ARZMOD",
            "description": description[:1200],
            "category": category,
            "author": author,
            "version": version,
            "game": "Arizona Mobile",
            "loader": "",
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "enabled": True,
            "source": {
                "type": "external",
                "listingUrl": final_url,
                **({"downloadUrl": download} if download else {}),
                "publisher": "ARZMOD",
                "syncMode": "public-page"
            }
        }
    except Exception as exc:
        print(f"SKIP {url}: {exc}")
        return None


def main():
    try:
        with open(CATALOG, encoding="utf-8") as handle:
            old = json.load(handle)
    except FileNotFoundError:
        old = {"schemaVersion": 1, "catalogVersion": 0, "items": []}

    existing = {item.get("id"): item for item in old.get("items", []) if item.get("id")}
    urls = collect_pages_and_mods()
    print(f"Found {len(urls)} public ARZMOD detail pages")
    if not urls:
        raise RuntimeError("No public ARZMOD detail pages discovered; catalog unchanged.")

    imported = []
    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = [executor.submit(parse_detail, url) for url in urls]
        for future in as_completed(futures):
            item = future.result()
            if item:
                imported.append(item)

    if not imported:
        raise RuntimeError("No detail pages parsed; catalog unchanged.")
    for item in imported:
        existing[item["id"]] = item

    merged = sorted(existing.values(), key=lambda item: (item.get("category", ""), item.get("name", "").lower()))
    old["schemaVersion"] = 1
    old["catalogVersion"] = int(old.get("catalogVersion", 0)) + 1
    old["updatedAt"] = datetime.now(timezone.utc).isoformat()
    old["items"] = merged
    with open(CATALOG, "w", encoding="utf-8") as handle:
        json.dump(old, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    direct = sum(bool(item.get("source", {}).get("downloadUrl")) for item in imported)
    print(f"Catalog updated: {len(imported)} ARZMOD entries; {direct} direct download URLs; {len(imported)-direct} publisher-page fallback entries; total {len(merged)}")


if __name__ == "__main__":
    main()
