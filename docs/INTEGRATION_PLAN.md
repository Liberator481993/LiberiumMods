# Launcher and NeoMloader integration

Both clients consume the same catalog:

`https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`

## Liberium Launcher

1. Fetch catalog JSON over HTTPS and cache the last-known-good response.
2. Filter by game, loader, category, and enabled status.
3. Show source, author, version, changelog, and compatibility metadata.
4. Download first-party files and verify SHA-256.
5. Install into the selected NeoMloader directory with a backup/rollback path.
6. Import the user's own Lua/TXT files into that same directory.

## In-game Script Manager

The personal Liberium Script Manager fork uses the existing in-game WebView tab and the same catalog and file URLs.

1. The WebView page loads the same catalog JSON as the Launcher.
2. It shows the same search, categories, author, version, and install state.
3. It sends download/install/remove/status actions through the Script Manager's WebViews bridge.
4. The Lua manager performs file operations in its own NeoMloader working directory and loads a downloaded Lua script.
5. The manager and Launcher see the same files because both target the NeoMloader directory.

The exact bridge contract and current verified manager callbacks are documented in [LIBERIUM_IN_GAME_STORE.md](LIBERIUM_IN_GAME_STORE.md). The in-game path is not considered complete until page-to-Lua messaging and a real script installation are verified on the device.

## Sources and safety

- First-party Liberium files are served from this repository and carry a SHA-256.
- Third-party Arizona Mods entries retain their original author and listing URL. One-tap installation is enabled only for documented public direct Lua/TXT file URLs.
- Do not bypass login, payment, access controls, or mirror third-party files without permission.
- Treat catalog text and URLs as untrusted input. Allow only HTTPS download links and sanitize filenames.
- Updates are staged and validated before replacing an existing file; keep a rollback copy.
