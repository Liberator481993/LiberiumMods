# Liberium personal store — in-game integration

This is the integration contract for the Liberium-owned store used by both:
- Liberium Launcher (native Android UI);
- NeoMloader Script Manager (the in-game WebView tab).

## Shared source of truth

Catalog:
`https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`

The Launcher and the in-game store must show the same entries and versions. Script files are installed into the same NeoMloader working directory, not into a second store-specific folder.

## Existing Script Manager capabilities verified from the user's installed Script Manager source

The current manager already exposes a WebView store tab and handles these JSON actions from its page:

- `downloadFile`: asks for confirmation, downloads into the NeoMloader working directory when `type: "mod"`, reports progress, and loads a non-archive Lua file.
- `removeFile`: asks for confirmation, unloads a Lua script if it is running, and deletes the file.
- `isModInstalled`: checks whether a file exists and reports its size.
- `cancelTask`: cancels an active download.
- `scriptSession`: stores the active store session ID.

The manager sends these callbacks to the page:
- `webInitialize()`
- `scriptVersion(versionNumber)`
- `onDownloadProgress(task, stage, filename, progress)`
- `onInstallStage(stage)`
- `setFilename(filename)`
- `setModInstalled(filename, installed, size?)`

The current manager also has a page-host allowlist in `isAllowedUrl()` and an existing `showAds()` call in the download path. A Liberium personal fork must add the Liberium store origin to the allowlist and remove the ad/VIP dependency from the download path. It must not change the underlying NeoMloader script enumeration or the user's existing script files.

## Store action payloads

The store page sends JSON messages using the Script Manager WebViews library's supported answer mechanism. Payloads:

```json
{ "action": "downloadFile", "name": "Example.lua", "url": "https://raw.githubusercontent.com/owner/repo/main/Example.lua", "type": "mod", "zip": false, "task": "unique-task-id" }
{ "action": "isModInstalled", "name": "Example.lua", "type": "mod" }
{ "action": "removeFile", "name": "Example.lua", "type": "mod", "zip": false }
{ "action": "cancelTask", "task": "unique-task-id" }
```

All filenames must be sanitized to a single Lua/TXT filename. The store page must never pass a path supplied by catalog metadata. The Lua side resolves the destination to the NeoMloader working directory.

## Download rules

- First-party Liberium files are served from this repository and carry a SHA-256 in the catalog. The client verifies the hash before install.
- Third-party Arizona Mods entries retain their original author and listing URL. Only a documented public direct Lua/TXT file URL can be installed directly; metadata-only entries remain unavailable in one-tap mode.
- No login bypass, paywall bypass, private endpoint scraping, or unauthorized mirroring.
- Downloads are temporary until validated. An update preserves the old file until the new file is fully downloaded and validated.
- ZIP bundles are not treated as Lua scripts; they require a separate explicit archive-install flow and user confirmation.

## Current implementation boundary

The native Launcher already has a catalog reader, folder picker, Lua/TXT importer, direct downloader, and backup/rollback install path. The in-game Script Manager protocol above is verified from its Lua source. The remaining integration work is to ship the Liberium-owned WebView page and a tested personal Script Manager fork with the bridge transport adapted to the installed `webviews` library. Do not mark the in-game store as working until a real device test confirms the page-to-Lua message path and a downloaded test script appears in `script.list()`.
