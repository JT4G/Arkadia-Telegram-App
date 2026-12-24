# Arkadia Telegram App

A Windows desktop utility for managing multiple Telegram bots, discovering
available notification destinations and checking permissions. Created by
[JT4G](https://jt4g.com).

![Arkadia Telegram App v1.0.9 — Windows desktop interface](docs/arkadia-telegram-app.webp)

## Features

- Save multiple verified BotFather tokens in a local Windows DPAPI-encrypted
  vault (encrypted for the current Windows user, not a portable plaintext file).
- Bot name, username, ID, capabilities and webhook status.
- Discover private chats, groups, supergroups and channels from up to 100
  pending updates; retain discovered destinations with their bot.
- Look up a known numeric Chat ID or public @channel username.
- Inspect chat metadata and the bot's membership and available permissions.
- Copy Bot IDs, Chat IDs and public usernames; send a confirmed test message.
- Copy all known destinations for the selected bot as a tab-separated table
  (Name, Type, Chat ID) via the table button, chat context menu or Ctrl+Shift+C.
- Remove a local saved bot or destination without modifying Telegram itself.

## Windows

Download the latest stable Windows version from the
[GitHub Releases page](https://github.com/JT4G/Arkadia-Telegram-App/releases/latest).

| File | Description |
| --- | --- |
| `Arkadia-Telegram-App.exe` | Standalone, no installation |
| `Arkadia-Telegram-App-Setup.exe` | Setup wizard and uninstaller |
| `*.sha256` | SHA-256 checksum for the corresponding executable |

Development builds remain available as ZIP artifacts on the
[Actions page](https://github.com/JT4G/Arkadia-Telegram-App/actions).
Extract artifacts before running the executable.

Both are Windows 10/11 x64 builds, require no separate Python installation,
and include a SHA-256 checksum file. Both are unsigned; verify the source and
checksum before running them. Windows may warn about the unknown publisher.
The installer uses a per-user install directory, with a Start menu shortcut
and an optional desktop shortcut. No administrator rights are normally needed.
Close any running copies before installing, updating or uninstalling.

Both versions (including the source version) use the same encrypted vault for
the current Windows user. Uninstalling leaves the vault in place intentionally.
The standalone executable is not a portable data vault.

### Build locally

Install 64-bit Python 3.12 from [python.org](https://www.python.org/downloads/)
with the Windows launcher. To run from source:

```powershell
py -3.12 app.py
```

To build the standalone executable:

```powershell
.\build.ps1
```

To build both, also install [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(version 6.3 or later), then run:

```powershell
.\build.ps1 -Installer
```

If the standalone executable is already built from the current source,
`.\uild-installer.ps1` only compiles the installer. Both outputs are in
`dist`. PyInstaller and Inno Setup are build-time dependencies only.

## Telegram discovery limitations

Telegram's Bot API does not expose a complete bot-membership roster.
**Discover chats** reads the currently available unconfirmed updates once,
without passing an offset or changing allowed update types. Updates already
consumed by another application or expired from Telegram are not discoverable
this way. Only chat metadata is kept; message contents are discarded.

Discovery is blocked if a webhook is configured, because getUpdates is
incompatible with an active webhook. The app never changes or deletes webhooks.
Even a one-shot getUpdates request can conflict with another active polling
consumer, so discovery is explicit and warns first. Use **Lookup chat** for
production bots or when you already know the Chat ID. Start your bot or send
it an appropriate message/post before discovering a new chat; it must have
permission to receive that update.

The test-message composer shows the selected bot and destination. Each explicit
Send message action sends one message; the composer stays open for further edits
and sends until closed. Telegram still enforces the bot's access and permissions.

## Storage and privacy

The bot vault is stored at:

```text
%LOCALAPPDATA%\Arkadia\TelegramApp\bots.dat
```

All tokens and saved destinations in this file are encrypted using Windows
current-user DPAPI. The app does not use a plaintext fallback or write tokens
to the repository, logs or clipboard. Tokens are held in process memory while
the app runs and sent only to the official Telegram HTTPS Bot API. DPAPI
protects against casual disk disclosure, not malware running as the same user.
A vault generally cannot be moved to another Windows user/computer and unlocked.

On other operating systems, local development is session-only and does not
save tokens. A failed vault unlock is never silently replaced. Removing a bot
from the app removes the local saved record, not the actual Telegram bot.
Rotate compromised bot tokens in BotFather.

## Tests

```powershell
py -3.12 -m unittest -v
```

The API tests use mocked responses. The real DPAPI round-trip test runs on Windows.

## Publishing a release

To publish a new stable release, update the version in `app.py`, then set
`release/version.txt` to that same version and update `release/notes.md`.
Committing the changed release version to main triggers the **Publish Windows
release** workflow. It rebuilds both executables, runs the Windows and installer
tests, verifies the SHA-256 files, and publishes the versioned GitHub Release.
Normal development commits continue to produce Actions artifacts only.
The release workflow will not overwrite an existing tag or release.
