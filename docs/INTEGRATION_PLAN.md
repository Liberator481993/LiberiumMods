# Launcher and NeoMloader integration

Both clients should consume:

`https://raw.githubusercontent.com/Liberator481993/LiberiumMods/main/catalog/catalog.json`

1. Fetch catalog JSON with HTTPS.
2. Cache last-known-good catalog.
3. Filter by game, loader, category, and enabled status.
4. Show a source badge: Liberium or Arizona Mods / external.
5. Download first-party files from GitHub and verify SHA-256.
6. For external items, direct users to the canonical publisher URL unless a permitted stable download endpoint is documented.
7. Display versions and update availability from catalog metadata.

Treat catalog text and URLs as untrusted input. Allow only HTTPS download links.
