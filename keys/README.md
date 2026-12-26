# keys/

This folder carries API keys to another Mac. Git ignores everything here except this file.

- `sma keys export` (run in `engine/` with `uv run`) writes this Mac's keys from the Keychain into this folder. The files are readable by you only.
- On the new Mac, copy this folder into the repo, then start the engine. Every key found here fills an empty Keychain entry. Keys you change later in Studio win over these files.
- You can also drop in by hand:
  - the `client_secret_….json` file Google Cloud offers (the YouTube OAuth client)
  - `tiktok_client.json`: `{"client_key": "…", "client_secret": "…"}`
  - `<name>.txt` for `gemini_api_key`, `pexels_api_key`, `anthropic_api_key` or `telegram_bot_token`

Account logins (YouTube channels, TikTok accounts) are not carried. Sign each one in again from Settings → Accounts.
Copy this folder through a private channel such as AirDrop or a USB drive, never a public link.
