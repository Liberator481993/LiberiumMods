# Liberium Mods

Public catalog and distribution source for the Liberium Launcher and future NeoMloader in-game Script Manager.

## Sources

- **Liberium**: scripts maintained by Liberator481993 and distributed from this repository. Add a script entry to `catalog/catalog.json` and upload its file under `scripts/<category>/<slug>/`.
- **Arizona Mods**: third-party listings are represented as external-source entries. The launcher must link downloads to the original publisher/source. Liberium does not mirror third-party files without permission.

## Catalog

Raw catalog URL:

`https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`

Schema: `catalog/schema-v1.json`

## Publishing a Liberium script

1. Add the script file under `scripts/<category>/<slug>/`.
2. Add/update its entry in `catalog/catalog.json`.
3. Increase `version` whenever the distributed file changes.
4. Set `downloadUrl` to the raw GitHub URL for the exact file.
5. Set `sha256` to the file's SHA-256 digest.
6. Commit both the script and catalog together.

## Third-party entries

Third-party entries use `source.type = "external"`, identify the original publisher and canonical listing URL, and must not point to a Liberium mirror unless redistribution is explicitly authorized. Automatic syncing is only enabled when the source provides a permitted stable feed/API or explicit permission.

## Compatibility

Catalog format v1 is intentionally simple JSON so Android launcher and NeoMloader clients can consume the same data. Clients should ignore unknown fields and entries marked `enabled: false`.
