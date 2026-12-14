# Publishing and updating scripts

## First-party Liberium script
- Store the source file under `scripts/<category>/<slug>/`.
- Use a stable lowercase `id` in the catalog.
- Set `source.type` to `liberium`.
- Set `source.repository` to `Liberator481993/LiberiumMods`.
- Set `source.filePath` and `source.downloadUrl` to the exact file.
- Calculate SHA-256 for the exact uploaded bytes and store it in `source.sha256`.
- Increment the script version and catalogVersion on every release.

## Third-party Arizona Mods listing
- Set `source.type` to `external`.
- Preserve original author/publisher and canonical listing URL.
- Link downloads to the original publisher's page or officially provided file URL.
- Do not bypass authentication/access controls or mirror third-party files without permission.
- Use feed/API sync only after a documented feed/API or permission is confirmed. Until then use manual verification.

## Client behavior
Fetch the raw catalog over HTTPS, cache the last valid response, validate required fields, and clearly report refresh errors. Verify SHA-256 for first-party downloads. External downloads should use the original source's documented flow.
