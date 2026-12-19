# Liberium Mods

Public catalog and distribution source for the Liberium Launcher and NeoMloader in-game Script Manager.

## Personal store

- Web store: `https://liberator481993.github.io/LiberiumMods/store/` (available after the Pages workflow is enabled and deployed).
- Shared catalog: `https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`
- The Launcher and in-game Script Manager use the same catalog and install into the same NeoMloader folder.
- The in-game integration installer is `scripts/tools/LiberiumStore_Installer.lua`. It backs up the installed Script Manager before patching it.

## Sources

- **Liberium**: scripts maintained by Liberator481993 and distributed from this repository. Add a script entry to `catalog/catalog.json` and upload its file under `scripts/<category>/<slug>/`.
- **Arizona Mods**: third-party listings are represented as external-source entries. Public direct Lua/TXT files can be installed in-app; metadata-only entries remain listed but do not get a fake download button.

## Publishing a Liberium script

1. Add the script file under `scripts/<category>/<slug>/`.
2. Add/update its entry in `catalog/catalog.json`.
3. Increase `version` whenever the distributed file changes.
4. Set `downloadUrl` to the raw GitHub URL for the exact file.
5. Set `sha256` to the file's SHA-256 digest.
6. Commit both the script and catalog together.

## Compatibility

Catalog format v1 is intentionally simple JSON so Android launcher and NeoMloader clients can consume the same data. Clients should ignore unknown fields and entries marked `enabled: false`.
