# Liberium personal store — in-game integration

This is the integration contract for the Liberium-owned store used by both:
- Liberium Launcher (native Android UI);
- NeoMloader Script Manager (the in-game WebView tab).

## Shared source of truth

Catalog:
`https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`

Web store:
`https://liberator481993.github.io/LiberiumMods/store/`

The Launcher and the in-game store show the same entries and versions. Script files are installed into the same NeoMloader working directory, not into a second store-specific folder.

## Existing Script Manager capabilities verified from the user's installed source

The current manager already exposes a WebView store tab and handles these JSON actions from its page:

- `downloadFile`: asks for confirmation, downloads into the NeoMloader working directory when `type: "mod"`, reports progress, and loads a non-archive Lua file.
- `removeFile`: asks for confirmation, unloads a Lua script if it is running, and deletes the file.
- `isModInstalled`: checks whether a file exists and reports its size.
- `cancelTask`: cancels an active download. The page tracks each task ID separately so cancellation and errors clear the correct card even when the manager changes the displayed filename.
- `scriptSession`: stores the active store session ID.

The manager sends these callbacks to the page:
- `webInitialize()`
- `scriptVersion(versionNumber)`
- `onDownloadProgress(task, stage, filename, progress)`
- `onInstallStage(stage)`
- `setFilename(filename)`
- `setModInstalled(filename, installed, size?)`

The WebViews library routes page console messages to the Lua callback as `WV_ANSWER`; the store page sends JSON via `console.log(JSON.stringify(payload))`, matching the manager's `cjson.decode(data.msg)` handler.

## Added in this branch

- `store/index.html`: mobile-first Liberium store UI. It reads the shared catalog, shows authors/categories/versions, checks installed files, and sends install/remove actions to the in-game manager.
- `store/16kb.rofl`: the availability probe expected by the current manager.
- `scripts/tools/LiberiumStore_Installer.lua`: system installer for the Script Manager 2.1 ARZMOD source file found in the current APK. It creates an original backup, changes the store URL to Liberium, removes the rewarded-ad call, validates public HTTPS Lua/TXT sources and safe filenames, and stages updates through a temporary file with rollback. It appears under **Инструменты**, not **Мои (Liberium)**.
- `.github/workflows/pages.yml`: deploys the store site after the branch is merged to `main` and GitHub Pages is available.

The installer intentionally refuses an unrecognized Script Manager version instead of modifying a different file blindly.

## Store action payloads

```json
{ "action": "downloadFile", "name": "Example.lua", "url": "https://raw.githubusercontent.com/owner/repo/main/Example.lua", "type": "mod", "zip": false, "task": "unique-task-id" }
{ "action": "isModInstalled", "name": "Example.lua", "type": "mod" }
{ "action": "removeFile", "name": "Example.lua", "type": "mod", "zip": false }
{ "action": "cancelTask", "task": "unique-task-id" }
```

All filenames must be sanitized to a single Lua/TXT filename. The store page never passes a destination path from catalog metadata. The Lua side resolves the destination to the NeoMloader working directory.

## Download rules

- First-party Liberium files are served from this repository and carry a SHA-256 in the catalog. The native Launcher verifies the hash before install. The in-game page stays self-contained and does not send the player to third-party listing pages; metadata-only entries show no direct-download action.
- Third-party Arizona Mods entries retain their original author and listing URL. Only a documented public direct Lua/TXT file URL can be installed directly; metadata-only entries remain listed but unavailable for one-tap download.
- No login bypass, paywall bypass, private endpoint scraping, or unauthorized mirroring.
- In-game updates are staged to a temporary file and retain a rollback copy before replacement.
- ZIP bundles are not treated as Lua scripts; they require a separate explicit archive-install flow.

## Verification still required

The integration was matched against the Script Manager 2.1 source file found in the current APK; that file's own header identifies MonetLoader 3.0.0. The user's runtime is NeoMloader, so the end-to-end patch and bridge still require an on-device check before calling compatibility confirmed. Before calling it finished, verify:
1. GitHub Pages deployment and the `16kb.rofl` probe.
2. The personal installer patches the exact Script Manager 2.1 file and leaves its backup.
3. The in-game WebView sends a JSON action to `WV_ANSWER`.
4. A test Lua file downloads, appears in `script.list()`, loads, and can be removed.
5. A failed update restores the previous file.
