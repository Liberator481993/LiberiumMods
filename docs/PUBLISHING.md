# Publishing and updating scripts

## First-party Liberium script
Use `source.type: liberium` for personal scripts. Use `source.type: system` only for launcher or Script Manager integration utilities; system entries are shown in the separate tools section and do not populate the personal scripts section.
- Store the source file under `scripts/<category>/<slug>/`.
- Use a stable lowercase `id` in the catalog.
- Set `source.type` to `liberium`.
- Set `source.repository` to `Liberator481993/LiberiumMods`.
- Set `source.filePath` and `source.downloadUrl` to the exact file.
- Calculate SHA-256 for the exact uploaded bytes and store it in `source.sha256`.
- Increment the script version and `catalogVersion` on every release.
- Publish the script and catalog entry in the same commit/PR.

## User's own scripts
- A personal Lua/TXT file can be imported from the Launcher into the connected NeoMloader folder; it then appears in the in-game Script Manager.
- To make it downloadable from the store on other installs, publish the file in this repository and add a first-party catalog entry with its SHA-256.
- Do not put access tokens or private credentials inside Lua files or the Android APK.

## Third-party Arizona Mods listing
- Set `source.type` to `external`.
- Preserve original author/publisher and canonical listing URL.
- Link downloads only to a documented public direct Lua/TXT file URL.
- Do not bypass authentication/access controls or mirror third-party files without permission.
- Use feed/API sync only after a documented feed/API or permission is confirmed. Until then use manual verification.

## Client behavior
Fetch the raw catalog over HTTPS, cache the last valid response, validate required fields, and clearly report refresh errors. Verify SHA-256 for first-party downloads. External downloads should use the original source's documented public direct-file flow.
