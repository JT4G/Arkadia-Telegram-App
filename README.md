# Arkadia Telegram App

A Windows desktop utility for managing multiple Telegram bots, discovering
available notification destinations and checking permissions. Created by
[JT4G](https://jt4g.com).

## Features

- Save multiple verified BotFather tokens in a local Windows DPAPI-encrypted
  vault (encrypted for the current Windows user, not a portable plaintext file).
- Bot name, username, ID, capabilities and webhook status.
- Discover private chats, groups, supergroups and channels from up to 100
  pending updates; retain discovered destinations with their bot.
- Look up a known numeric Chat ID or public @channel username.
- Inspect chat metadata and the bot's membership and available permissions.
- Copy Bot IDs, Chat IDs and public usernames; send a confirmed test message.
- Remove a local saved bot or destination without modifying Telegram itself.

## Windows

Download the Windows executable artifact from the repository's **Actions**
page after a successful **Build Windows app** workflow (GitHub may require
sign-in to download). Unzip the artifact and run `Arkadia-Telegram-App.exe`.
The executable is unsigned; verify the build source and hash before running it.
Python is not required for the packaged executable.

Alternatively, install Python 3.12 from [python.org](https://www.python.org/downloads/)
with the Windows launcher, and run from a repository checkout:

```powershell
py -3.12 app.py
```

To produce your own standalone executable:

```powershell
.\build.ps1
```

The result is `dist\Arkadia-Telegram-App.exe`. The runtime itself uses only
Python's standard library, with PyInstaller used only for packaging.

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

The test-message command sends only the user-confirmed message to the selected
chat. Telegram still enforces the bot's access and permissions.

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
