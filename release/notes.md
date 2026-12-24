## Arkadia Telegram App v1.0.9

A local Windows utility for managing Telegram notification bots and destinations.

- Multiple saved bots with Windows DPAPI-encrypted credential storage.
- Discover and look up chats, inspect bot permissions, and view webhook status.
- Copy individual Chat IDs or the entire destination table.
- Dark desktop interface and repeatable test-message composer with inline delivery feedback.
- Version number, Created by JT4G attribution and clickable jt4g.com link in the top-right header.

### Downloads

- **Arkadia-Telegram-App.exe** — standalone executable, no installation needed.
- **Arkadia-Telegram-App-Setup.exe** — per-user Windows installer with Start menu shortcut, optional desktop shortcut and uninstaller.
- **.sha256 files** — SHA-256 checksums for the corresponding executables.

Both packages target Windows 10/11 x64 and include the same application. No separate Python installation is needed. Close running copies before upgrading. Your existing encrypted vault is preserved for the same Windows user.

These executables are unsigned, so Windows may show an unknown-publisher warning. Verify the source and checksum before running.

Telegram does not expose a complete list of bot chat memberships; discovery uses available pending updates and manual lookups.

Created by [JT4G](https://jt4g.com).
