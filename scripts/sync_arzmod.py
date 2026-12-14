#!/usr/bin/env python3
"""Refresh public ARZMOD mod metadata and public download links.

Only public pages and links exposed without authentication are read. Files are
never mirrored into this repository; download URLs continue to point to ARZMOD.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, urlunparse, parse_qsl, urlencode

from playwright.sync_api import sync_playwright

BASE = "https://app.arzmod.com"
LISTING = BASE + "/mods"
CATALOG = "catalog/catalog.json"
MAX_PAGES = 20


def clean_url(value, base):
    if not value:
        return None
    url = urljoin(base, value.strip())
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return None
    return urlunparse(parsed._replace(fragment=""))


def page_links(page):
    return page.locator("a[href]").evaluate_all(
        """els => els.map(a => ({href:a.href, text:(a.innerText||a.textContent||'').trim()}))"""
    )


def extract_download_url(page, detail_url):
    links = page_links(page)
    candidates = []
    for item in links:
        text = (item.get("text") or "").lower()
        href = clean_url(item.get("href"), detail_url)
        if not href or href.rstrip("/") == detail_url.rstrip("/"):
            continue
        path = urlparse(href).path.lower()
        if any(word in text for word in ("скачать", "download")) or any(
            path.endswith(ext) for ext in (".lua", ".zip", ".rar", ".7z", ".apk", ".cleo", ".txt")
        ) or "/download/" in path:
            candidates.append(href)
    for href in candidates:
        if "/login" not in href.lower():
            return href
    return None


def read_text(page):
    return page.locator("body").inner_text(timeout=10000)


def line_after(lines, pattern):
    for i, line in enumerate(lines):
        if re.search(pattern, line, re.I):
            value = re.sub(pattern, "", line, flags=re.I).strip(" :\t")
            if value:
                return value
            if i + 1 < len(lines):
                return lines[i + 1].strip()
    return ""


def parse_detail(browser, url):
    page = browser.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=18000)
        page.wait_for_timeout(700)
        title = page.locator("h1").first.inner_text(timeout=3500).strip()
        body = read_text(page)
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        author = line_after(lines, r"Автор(?: мода| сборки)?\s*:")
        version_match = re.search(r"Версия\s*([0-9][A-Za-z0-9._+-]*)", body, re.I)
        version = version_match.group(1) if version_match else ""
        description = ""
        for i, line in enumerate(lines):
            if line.lower() in {"описание", "описание:"}:
                description = " ".join(lines[i + 1:i + 5]).strip()
                break
        category = "Скрипты"
        if "/modpack/" in url:
            category = "Сборки"
        elif any(x in body.lower() for x in ("визуал", "интерфейс")):
            category = "Интерфейс"
        download = extract_download_url(page, url)
        if not download:
            # Some public mod pages use a JavaScript download button instead of an anchor.
            controls = [
                page.get_by_role("button", name=re.compile("скачать|download", re.I)).first,
                page.get_by_role("link", name=re.compile("скачать|download", re.I)).first
            ]
            for control in controls:
                if download or not control.count():
                    continue
                try:
                    with page.expect_download(timeout=4000) as pending:
                        control.click(timeout=2500)
                    download = clean_url(pending.value.url, url)
                except Exception:
                    if page.url != url and "/login" not in page.url.lower():
                        download = clean_url(page.url, url)
        return {
            "id": "arzmod-" + url.rstrip("/").split("/")[-1].lower(),
            "name": title or "Мод ARZMOD",
            "description": description[:1200],
            "category": category,
            "author": author or "Автор указан на ARZMOD",
            "version": version or "Последняя",
            "game": "Arizona Mobile",
            "loader": "",
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "enabled": True,
            "source": {
                "type": "external",
                "listingUrl": url,
                **({"downloadUrl": download} if download else {}),
                "publisher": "ARZMOD",
                "syncMode": "public-page"
            }
        }
    except Exception as exc:
        print(f"SKIP {url}: {exc}")
        return None
    finally:
        page.close()


def collect_listing_urls(page, start_url):
    found = set()
    visited = set()
    queue = [start_url]
    while queue and len(visited) < MAX_PAGES:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        try:
            page.goto(current, wait_until="domcontentloaded", timeout=18000)
            page.wait_for_timeout(900)
            # Some ARZMOD builds reveal additional entries through infinite scroll or a
            # "load more" button instead of numbered pagination.
            for _ in range(12):
                before = page.locator('a[href*="/mod/"]').count()
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(500)
                more = page.get_by_role("button", name=re.compile("ещё|еще|загрузить|показать|more", re.I)).first
                if more.count():
                    try:
                        more.click(timeout=2000)
                        page.wait_for_timeout(700)
                    except Exception:
                        pass
                after = page.locator('a[href*="/mod/"]').count()
                if after <= before and not more.count():
                    break
            for item in page_links(page):
                href = clean_url(item.get("href"), current)
                if not href:
                    continue
                path = urlparse(href).path
                if urlparse(href).hostname == "app.arzmod.com" and (
                    re.fullmatch(r"/mod/[^/]+/?", path) or re.fullmatch(r"/modpack/[^/]+/?", path)
                ):
                    found.add(href)
                elif path == "/mods" and href != current and (
                    "page=" in href or re.search(r"\b(след|next|2|3|4|5)\b", (item.get("text") or "").lower())
                ):
                    if href not in visited:
                        queue.append(href)
            # Also follow an explicit next-page control when present.
            next_link = page.locator('a:has-text("Следующая"), a:has-text("Далее"), a:has-text("Next")').first
            if next_link.count():
                href = clean_url(next_link.get_attribute("href"), current)
                if href and href not in visited:
                    queue.append(href)
        except Exception as exc:
            print(f"LIST PAGE ERROR {current}: {exc}")
    return sorted(found)


def main():
    os.makedirs("catalog", exist_ok=True)
    try:
        with open(CATALOG, encoding="utf-8") as handle:
            old = json.load(handle)
    except FileNotFoundError:
        old = {"schemaVersion": 1, "catalogVersion": 1, "items": []}

    existing = {item.get("id"): item for item in old.get("items", []) if item.get("id")}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(LISTING, wait_until="domcontentloaded", timeout=18000)
        page.wait_for_timeout(900)
        urls = collect_listing_urls(page, LISTING)
        browser.close()

    print(f"Found {len(urls)} public ARZMOD detail pages")
    if not urls:
        raise RuntimeError("ARZMOD returned no public mod links; refusing to replace the catalog with an empty list.")
    def scrape_chunk(chunk):
        results = []
        with sync_playwright() as worker_playwright:
            worker_browser = worker_playwright.chromium.launch(headless=True)
            for url in chunk:
                item = parse_detail(worker_browser, url)
                if item:
                    results.append(item)
            worker_browser.close()
        return results

    chunks = [urls[index::4] for index in range(4)]
    imported = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for batch in executor.map(scrape_chunk, chunks):
            imported.extend(batch)

    if not imported:
        raise RuntimeError("No mod detail pages could be parsed; existing catalog was left unchanged.")
    for item in imported:
        existing[item["id"]] = item
    merged = list(existing.values())
    merged.sort(key=lambda x: (x.get("category", ""), x.get("name", "").lower()))
    old["schemaVersion"] = 1
    old["catalogVersion"] = int(old.get("catalogVersion", 0)) + 1
    old["updatedAt"] = datetime.now(timezone.utc).isoformat()
    old["items"] = merged
    with open(CATALOG, "w", encoding="utf-8") as handle:
        json.dump(old, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    direct = sum(1 for item in imported if item.get("source", {}).get("downloadUrl"))
    print(f"Catalog updated: {len(imported)} ARZMOD entries; {direct} public direct download URLs; {len(imported)-direct} listing-only entries")


if __name__ == "__main__":
    main()
