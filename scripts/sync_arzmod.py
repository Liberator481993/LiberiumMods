#!/usr/bin/env python3
"""Sync publicly accessible ARZMOD listings into Liberium's catalog.

Only public metadata and download links are indexed. Third-party files are not
mirrored. Every entry keeps its original publisher page and author attribution.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, parse_qs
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
SCRIPT_EXTENSIONS = {".lua", ".txt"}
AD_HOST_MARKERS = ("googlesyndication", "doubleclick", "googleadservices", "googletagmanager", "google-analytics", "pagead")


def valid_script_download(value, suggested_filename=""):
    """Accept only HTTPS links that resolve to an actual Lua/TXT download candidate."""
    if not value or not value.startswith("https://"):
        return False
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    trusted_host = host in {
        "app.arzmod.com", "raw.githubusercontent.com", "github.com",
        "githubusercontent.com", "cdn.jsdelivr.net",
    } or host.endswith(".githubusercontent.com")
    if not trusted_host or any(marker in host for marker in AD_HOST_MARKERS):
        return False
    filename = suggested_filename or parsed.path.rsplit("/", 1)[-1]
    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in SCRIPT_EXTENSIONS:
        return False
    return True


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

def parse_detail(page, url):
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(450)
        title = page.locator("h1").first.inner_text(timeout=5000).strip()
        body = page.locator("body").inner_text(timeout=10000)
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        author = ""
        for i, line in enumerate(lines):
            if re.match(r"Автор(?: мода| сборки)?\s*:?\s*$", line, re.I):
                if i + 1 < len(lines):
                    author = lines[i + 1].strip()
                break
            match = re.match(r"Автор(?: мода| сборки)?\s*:\s*(.+)", line, re.I)
            if match:
                author = match.group(1).strip()
                break
        if not author:
            author = "Автор указан на ARZMOD"
        version_match = re.search(r"Версия\s*([0-9][A-Za-z0-9._+-]*)", body, re.I)
        date_match = re.search(
            r"(?:Обновлено|Обновл[её]но|Дата обновления|Изменено)\s*:?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?:\s+\d{1,2}:\d{2})?)",
            body, re.I
        )
        version = version_match.group(1) if version_match else (date_match.group(1) if date_match else "Последняя")
        description = ""
        for i, line in enumerate(lines):
            if line.lower().rstrip(":") == "описание":
                description = " ".join(lines[i + 1:i + 8]).strip()
                break
        download_filename = ""
        captured_downloads = []
        def capture_response(response):
            try:
                headers = response.headers
                disposition = headers.get("content-disposition", "")
                content_type = headers.get("content-type", "").lower()
                filename_match = re.search(r'filename\*?=(?:UTF-8\'\')?["\']?([^;"\']+)', disposition, re.I)
                suggested = filename_match.group(1).strip() if filename_match else ""
                is_script_response = (
                    "attachment" in disposition.lower()
                    or "octet-stream" in content_type
                    or "x-lua" in content_type
                    or bool(re.search(r"\\.(lua|txt)(?:$|[?#])", response.url, re.I))
                )
                if response.status == 200 and is_script_response and (
                    "javascript" not in content_type and "html" not in content_type and "json" not in content_type
                ) and valid_script_download(response.url, suggested):
                    captured_downloads.append((response.url, suggested))
            except Exception:
                pass
        page.on("response", capture_response)

        elements = page.locator("a[href],button,[role=button]").evaluate_all(
            "els => els.map(a => ({href:a.href||a.getAttribute('href')||'', text:(a.innerText||a.textContent||'').trim(), "
            "onclick:a.getAttribute('onclick')||'', dataUrl:a.getAttribute('data-url')||a.getAttribute('data-href')||''}))"
        )
        download = None
        for element in elements:
            href = element.get("href") or element.get("dataUrl") or ""
            label = (element.get("text") or "").lower()
            parsed = urlparse(href)
            if href.startswith("https://") and href.rstrip("/") != url.rstrip("/") and (
                "скачать" in label or "download" in label
            ) and "/login" not in href.lower() and valid_script_download(href):
                download = href
                break

        if not download:
            control = page.locator("a,button,[role=button]").filter(
                has_text=re.compile("скачать|download", re.I)
            ).first
            if control.count():
                try:
                    with page.expect_download(timeout=4500) as pending:
                        control.click(timeout=2000)
                    downloaded = pending.value
                    candidate = downloaded.url
                    suggested = downloaded.suggested_filename
                    if valid_script_download(candidate, suggested):
                        download = candidate
                        download_filename = suggested
                except Exception:
                    try:
                        with page.expect_popup(timeout=1800) as popup_info:
                            control.click(timeout=1500)
                        popup = popup_info.value
                        popup.wait_for_load_state("domcontentloaded", timeout=2500)
                        if popup.url.startswith("https://") and popup.url.rstrip("/") != url.rstrip("/"):
                            download = popup.url
                    except Exception:
                        page.wait_for_timeout(900)
                if not download and page.url.startswith("https://") and page.url.rstrip("/") != url.rstrip("/"):
                    download = page.url
                if not download and captured_downloads:
                    download, captured_name = captured_downloads[-1]
                    download_filename = captured_name
        page.remove_listener("response", capture_response)
        category = "Сборки" if "/modpack/" in urlparse(url).path else "Скрипты"
        if any(word in body.lower() for word in ("визуал", "интерфейс")):
            category = "Интерфейс"
        slug = urlparse(url).path.rstrip("/").split("/")[-1].lower()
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
                "listingUrl": url,
                **({"downloadUrl": download} if download and urlparse(download).scheme == "https" else {}),
                **({"fileName": download_filename or urlparse(download).path.rstrip("/").split("/")[-1]} if download and (download_filename or urlparse(download).path.rstrip("/").split("/")[-1]) else {}),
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

    def scrape_chunk(chunk):
        results = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            for url in chunk:
                item = parse_detail(page, url)
                if item:
                    results.append(item)
            context.close()
            browser.close()
        return results

    chunks = [urls[index::6] for index in range(6)]
    imported = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        for batch in executor.map(scrape_chunk, chunks):
            imported.extend(batch)

    if not imported:
        raise RuntimeError("No detail pages parsed; catalog unchanged.")
    for item in imported:
        previous = existing.get(item["id"])
        if previous:
            old_source = previous.get("source", {})
            new_source = item.get("source", {})
            compared = ("name", "description", "author", "version", "category")
            same_metadata = all(previous.get(key) == item.get(key) for key in compared) and (
                old_source.get("downloadUrl") == new_source.get("downloadUrl")
            )
            if same_metadata:
                item["updatedAt"] = previous.get("updatedAt", item["updatedAt"])
            else:
                item["updatedAt"] = datetime.now(timezone.utc).isoformat()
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
    # Clean legacy false positives (ad JavaScript, HTML pages, and unsupported formats)
    # from the merged catalog as well, not only from newly scraped entries.
    for item in merged:
        source = item.get("source", {})
        candidate = source.get("downloadUrl")
        if candidate and not valid_script_download(candidate, source.get("fileName", "")):
            source.pop("downloadUrl", None)
            source.pop("fileName", None)
    with open(CATALOG, "w", encoding="utf-8") as handle:
        json.dump(old, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    direct = sum(bool(item.get("source", {}).get("downloadUrl")) for item in merged)
    print(f"Catalog updated: {len(imported)} ARZMOD entries; {direct} verified Lua/TXT download candidates; {len(merged)-direct} entries without direct files; total {len(merged)}")


if __name__ == "__main__":
    main()
